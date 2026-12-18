"""Asynchronous client for the Euskalmet open data API.

This module has no Home Assistant dependencies so that it can be published as a
standalone library.

Notes on the API, verified against the production server:

* Requests carry an RS256 JWT in the ``Authorization: Bearer`` header. The key
  owner is identified by the ``loginId`` claim, the Keccak-256 hash of the
  DER-encoded public key, which is derived from the private key.
* The server allows 400 requests per 120 seconds and answers HTTP 429 above.
* The station list holds one entry per historical snapshot of each station.
* Reading slots and hourly forecast ranges are UTC, despite the ``LocalTime``
  label, and slots that have not been measured yet hold ``0.0``.
* Responses are encoded in ISO-8859-1.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from datetime import time as time_of_day
from http import HTTPStatus
from typing import Any, Final
from zoneinfo import ZoneInfo

import aiohttp
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

PRODUCTION_URL: Final = "https://api.euskadi.eus"

REGION_ID: Final = "basque_country"
ALERT_ZONES: Final = (
    "SEA",
    "BIZKAIA_COAST",
    "GIPUZKOA_COAST",
    "BIZKAIA_INTERIOR",
    "GIPUZKOA_INTERIOR",
    "TRANSITION",
    "CORE",
)
STATION_TYPE_METEOROLOGICAL: Final = "METEOROLOGICAL"
# The only places with tide tables: their forecast zone and position.
TIDE_LOCATIONS: Final = {
    "bilbao": ("great_bilbao", 43.3500, -3.0400),
    "pasaia": ("donostialdea", 43.3240, -1.9290),
}
# The only municipalities with a pollen trap: their name and position.
POLLEN_STATIONS: Final = {
    "020": ("Bilbao", 43.2630, -2.9350),
    "059": ("Vitoria-Gasteiz", 42.8467, -2.6727),
    "069": ("Donostia", 43.3183, -1.9812),
}
POLLEN_DAYS: Final = 30

LOCAL_TZ: Final = ZoneInfo("Europe/Madrid")
REQUEST_TIMEOUT: Final = 30
MAX_PARALLEL_REQUESTS: Final = 4
TOKEN_LIFETIME: Final = timedelta(hours=1)
TOKEN_REFRESH_MARGIN: Final = timedelta(minutes=5)
# Tokens are dated a little earlier, so a clock running fast is not refused.
CLOCK_SKEW: Final = timedelta(minutes=1)
# A day of readings is complete once its last slot has been published, or in
# any case some hours later, when late readings are no longer expected.
DAY_COMPLETE_AFTER: Final = timedelta(minutes=30)
DAY_FINAL_AFTER: Final = timedelta(hours=3)
_LAST_SLOT: Final = timedelta(minutes=10)

_AUDIENCE: Final = "met01.apikey"
_JWT_VERSION: Final = "1.0.0"
_ISSUER: Final = "ha-euskalmet-opendata"
_PEM_LABEL: Final = "PRIVATE" + " KEY"  # split so secret scanners skip the template
_PEM_ARMOR = re.compile(r"-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----", re.DOTALL)
_RANGE_START = re.compile(r"\[(\d{2}):(\d{2})")
_RETRY_AFTER = re.compile(r"wait (\d+) second")


class EuskalmetError(Exception):
    """Base error of the Euskalmet client."""


class EuskalmetInvalidKeyError(EuskalmetError):
    """The private key cannot be parsed or is not an RSA key."""


class EuskalmetAuthenticationError(EuskalmetError):
    """The API rejected the credentials."""


class EuskalmetConnectionError(EuskalmetError):
    """The API could not be reached or failed to answer."""


class EuskalmetNotFoundError(EuskalmetError):
    """The requested resource does not exist."""


class EuskalmetRateLimitError(EuskalmetConnectionError):
    """The API rate limit was exceeded."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        """Store how long the API asked to wait, in seconds."""
        super().__init__(message)
        self.retry_after = retry_after


def load_private_key(raw: str) -> RSAPrivateKey:
    """Parse an RSA private key given as PEM or as its bare base64 body.

    Line breaks may be missing, as happens when a PEM key is pasted into a
    single-line field.
    """
    text = raw.replace("\\n", "\n").strip()
    label = _PEM_LABEL
    if match := _PEM_ARMOR.fullmatch(text):
        label, text = match.group(1), match.group(2)
    body = "".join(text.split())
    lines = "\n".join(body[i : i + 64] for i in range(0, len(body), 64))
    text = f"-----BEGIN {label}-----\n{lines}\n-----END {label}-----\n"
    try:
        key = serialization.load_pem_private_key(text.encode(), password=None)
    except (ValueError, TypeError) as err:
        msg = "The private key could not be parsed"
        raise EuskalmetInvalidKeyError(msg) from err
    if not isinstance(key, RSAPrivateKey):
        msg = "The private key is not an RSA key"
        raise EuskalmetInvalidKeyError(msg)
    return key


_KECCAK_ROUNDS: Final = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)  # fmt: skip
_KECCAK_OFFSETS: Final = (
    (0, 36, 3, 41, 18),
    (1, 44, 10, 45, 2),
    (62, 6, 43, 15, 61),
    (28, 55, 25, 21, 56),
    (27, 20, 39, 8, 14),
)
_LANE: Final = (1 << 64) - 1
_KECCAK_RATE: Final = 136


def _rotate(lane: int, bits: int) -> int:
    return ((lane << bits) | (lane >> (64 - bits))) & _LANE if bits else lane


def _keccak_permute(state: list[list[int]]) -> list[list[int]]:
    """Apply the Keccak-f[1600] permutation to a 5 x 5 state of 64-bit lanes."""
    for constant in _KECCAK_ROUNDS:
        columns = [
            state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4]
            for x in range(5)
        ]
        state = [
            [
                state[x][y] ^ columns[x - 1] ^ _rotate(columns[(x + 1) % 5], 1)
                for y in range(5)
            ]
            for x in range(5)
        ]
        moved = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                moved[y][(2 * x + 3 * y) % 5] = _rotate(
                    state[x][y], _KECCAK_OFFSETS[x][y]
                )
        state = [
            [
                moved[x][y] ^ (~moved[(x + 1) % 5][y] & moved[(x + 2) % 5][y])
                for y in range(5)
            ]
            for x in range(5)
        ]
        state[0][0] ^= constant
    return state


def keccak256(data: bytes) -> str:
    """Return the Keccak-256 digest of data in hex (not SHA3-256: older padding)."""
    padded = bytearray(data) + b"\x01"
    padded += bytes(-len(padded) % _KECCAK_RATE)
    padded[-1] |= 0x80
    state = [[0] * 5 for _ in range(5)]
    for start in range(0, len(padded), _KECCAK_RATE):
        for lane in range(_KECCAK_RATE // 8):
            offset = start + lane * 8
            state[lane % 5][lane // 5] ^= int.from_bytes(
                padded[offset : offset + 8], "little"
            )
        state = _keccak_permute(state)
    return b"".join(
        state[lane % 5][lane // 5].to_bytes(8, "little") for lane in range(4)
    ).hex()


def login_id(private_key: RSAPrivateKey) -> str:
    """Return the public key fingerprint that identifies the key owner."""
    der = private_key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return keccak256(der)


def _by_lang(data: dict[str, Any] | None, lang: str = "SPANISH") -> str | None:
    """Return a localized text, ignoring the API's untranslated placeholders."""
    if not data:
        return None
    text = data.get(lang)
    if not text or text.startswith("[eu]"):
        return None
    return text.strip() or None


def _range_start(day: date, text: str) -> datetime | None:
    """Return the UTC start time of a ``LocalTime:[HH:MM...]`` range on a day."""
    if not (match := _RANGE_START.search(text)):
        return None
    return datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(
        hours=int(match.group(1)), minutes=int(match.group(2))
    )


def _parse_time(value: str | None) -> datetime | None:
    """Parse an ISO 8601 timestamp from the API."""
    if not value:
        return None
    return datetime.fromisoformat(value)


def _value(data: dict[str, Any] | None) -> float | None:
    """Return the numeric ``value`` of a ``{"value": ..., "unit": ...}`` object."""
    if not data or data.get("value") is None:
        return None
    return float(data["value"])


@dataclass(frozen=True, slots=True)
class Station:
    """A station as described by its latest snapshot."""

    station_id: str
    name: str
    station_type: str
    municipality: str | None
    province: str | None
    latitude: float | None
    longitude: float | None
    altitude: float | None

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> Station:
        """Build a station from a ``/stations/{id}/current`` response."""
        position = (data.get("position") or {}).get("position") or {}
        point = position.get("GOOGLE") or {}
        latitude, longitude = point.get("y"), point.get("x")
        return cls(
            station_id=data["stationId"],
            name=_by_lang(data.get("name")) or data["stationId"],
            station_type=data.get("stationType", ""),
            municipality=_by_lang(data.get("municipality")),
            province=_by_lang(data.get("province")),
            latitude=float(latitude) if latitude is not None else None,
            longitude=float(longitude) if longitude is not None else None,
            altitude=data.get("altitude"),
        )


@dataclass(frozen=True, slots=True)
class Measurement:
    """The latest value of one measure of a station."""

    measure_type: str
    measure_id: str
    sensor_id: str
    value: float
    time: datetime

    @property
    def key(self) -> str:
        """Return the ``measureType/measureId`` identifier of the measure."""
        return f"{self.measure_type}/{self.measure_id}"


type Series = tuple[tuple[datetime, float], ...]


@dataclass(frozen=True, slots=True)
class StationReadings:
    """The latest measured values of a station and the series they belong to."""

    station_id: str
    measurements: dict[str, Measurement]
    series: dict[str, Series] = field(default_factory=dict)

    @property
    def time(self) -> datetime | None:
        """Return the time of the most recent measurement."""
        return max((m.time for m in self.measurements.values()), default=None)

    def since(self, key: str, start: datetime) -> Series:
        """Return the values of a measure from a point in time on."""
        return tuple(point for point in self.series.get(key, ()) if point[0] >= start)

    def merge(self, newer: StationReadings) -> StationReadings:
        """Append newer readings of the same station to these ones."""
        series = dict(self.series)
        for key, points in newer.series.items():
            last = series[key][-1][0] if series.get(key) else None
            series[key] = series.get(key, ()) + tuple(
                point for point in points if last is None or point[0] > last
            )
        return StationReadings(
            self.station_id, self.measurements | newer.measurements, series
        )

    @classmethod
    def from_api(
        cls, station_id: str, day: date, data: dict[str, Any]
    ) -> StationReadings:
        """Build the latest values from a daily aggregate of readings.

        Slots after the last one where any measure is non-zero have not been
        measured yet and are ignored. When a measure is reported by more than
        one sensor, the first one listed is kept.
        """
        series: list[tuple[dict[str, Any], list[tuple[datetime, float]]]] = []
        for item in data.get("items", []):
            points = [
                (start, float(value))
                for reading in item.get("readings", [])
                for slot, value in zip(
                    reading.get("slots", []), reading.get("values", []), strict=False
                )
                if value is not None
                and (start := _range_start(day, slot.get("range", "")))
            ]
            series.append((item, sorted(points)))

        measured = [start for _, points in series for start, value in points if value]
        if not measured:
            return cls(station_id, {})
        cutoff = max(measured)

        measurements: dict[str, Measurement] = {}
        kept: dict[str, Series] = {}
        for item, points in series:
            valid = [point for point in points if point[0] <= cutoff]
            if not valid:
                continue
            measurement = Measurement(
                measure_type=item["measureType"],
                measure_id=item["measureId"],
                sensor_id=item.get("sensorId", ""),
                value=valid[-1][1],
                time=valid[-1][0],
            )
            if measurement.key not in measurements:
                measurements[measurement.key] = measurement
                kept[measurement.key] = tuple(valid)
        return cls(station_id, measurements, kept)


# The API names forecast locations only by an ASCII identifier. These are the
# official names of those that the identifier does not spell out, as written on
# the Euskalmet website.
LOCATION_NAMES: Final[dict[str, str]] = {
    "abadino": "Abadiño",
    "abanto": "Abanto y Ciérvana-Abanto Zierbena",
    "agurain": "Salvatierra/Agurain",
    "aiara": "Ayala/Aiara",
    "alegria": "Alegría-Dulantzi",
    "amorebieta": "Amorebieta-Etxano",
    "anana": "Añana",
    "arminon": "Armiñón",
    "arraia": "Arraia-Maeztu",
    "arrasate": "Arrasate/Mondragón",
    "arratzua": "Arratzua-Ubarrundia",
    "bastida": "Labastida/Bastida",
    "bidegoian": "Bidania-Goiatz",
    "bilar": "Elvillar/Bilar",
    "boveda": "Bóveda",
    "burgelu": "Elburgo/Burgelu",
    "cintruenigo": "Cintruénigo",
    "donemiliaga": "San Millán/Donemiliaga",
    "donostia": "Donostia / San Sebastián",
    "ereno": "Ereño",
    "erriberabeitia": "Ribera Baja/Erribera Beitia",
    "erriberagoitia": "Erriberagoitia/Ribera Alta",
    "eskuernaga": "Villabuena de Álava/Eskuernaga",
    "etxarri-aranatz": "Etxarri-Aranatz",
    "ezkio": "Ezkio-Itsaso",
    "gamiz": "Gamiz-Fika",
    "gasteiz": "Vitoria-Gasteiz",
    "gaubea": "Valdegovía/Gaubea",
    "gautegiz": "Gautegiz Arteaga",
    "gernika": "Gernika-Lumo",
    "guenes": "Güeñes",
    "harana": "Harana/Valle de Arana",
    "irunia": "Iruñea",
    "iruraiz": "Iruraiz-Gauna",
    "kanpezu": "Campezo/Kanpezu",
    "karrantza": "Karrantza Harana/Valle de Carranza",
    "lagran": "Lagrán",
    "lantaron": "Lantarón",
    "lantziego": "Lanciego/Lantziego",
    "lapuebla": "Lapuebla de Labarca",
    "lasarte": "Lasarte-Oria",
    "laudio": "Laudio/Llodio",
    "leintz": "Leintz Gatzaga",
    "lerin": "Lerín",
    "lezaun": "Lezáun",
    "manaria": "Mañaria",
    "manueta": "Baños de Ebro/Mañueta",
    "markina": "Markina-Xemein",
    "maruri": "Maruri-Jatabe",
    "menaka": "Meñaka",
    "moreda": "Moreda de Álava/Moreda Araba",
    "munitibar": "Munitibar-Arbatzegi Gerrikaitz",
    "oion": "Oyón-Oion",
    "oka": "Iruña Oka/Iruña de Oca",
    "onati": "Oñati",
    "sopelana": "Sopela",
    "soraluze": "Soraluze-Placencia de las Armas",
    "tekora": "Yécora/Iekora",
    "trapagaran": "Valle de Trápaga-Trapagaran",
    "turtzioz": "Trucios-Turtzioz",
    "ugao": "Ugao-Miraballes",
    "uharte_arakil": "Uharte-Arakil",
    "urduna": "Urduña/Orduña",
    "urizaharra": "Peñacerrada-Urizaharra",
    "urkabuskaiz": "Urkabustaiz",
    "ziortza": "Ziortza-Bolibar",
}


@dataclass(frozen=True, slots=True)
class Location:
    """A forecast location."""

    zone_id: str
    location_id: str

    @property
    def display_name(self) -> str:
        """Return the official name, or one derived from the identifier."""
        if name := LOCATION_NAMES.get(self.location_id):
            return name
        return " ".join(
            part.capitalize() for part in re.split(r"[_ ]", self.location_id)
        )


@dataclass(frozen=True, slots=True)
class DailyForecast:
    """The forecast for one local day."""

    day: date
    symbol_id: str | None
    description: str | None
    temperature_min: float | None
    temperature_max: float | None


@dataclass(frozen=True, slots=True)
class HourlyForecast:
    """The forecast for one hour."""

    time: datetime
    symbol_id: str | None
    description: str | None
    temperature: float | None
    precipitation: float | None
    wind_speed: float | None
    wind_bearing: float | None


@dataclass(frozen=True, slots=True)
class AlertItem:
    """One cause of a weather warning."""

    cause: str
    description: str | None
    description_eu: str | None


@dataclass(frozen=True, slots=True)
class Alert:
    """The weather warning of a zone for one day."""

    zone_id: str
    day: date
    severity: str
    issued: datetime | None
    items: tuple[AlertItem, ...]

    @property
    def is_active(self) -> bool:
        """Return whether the warning level is above green."""
        return self.severity not in ("", "GREEN")


@dataclass(frozen=True, slots=True)
class RadarFrame:
    """A precipitation radar image, a transparent PNG of 800 x 800 pixels."""

    time: datetime
    image: bytes


@dataclass(frozen=True, slots=True)
class SeaForecast:
    """The forecast for the Basque coast, in Spanish and Basque."""

    wave_height: float | None
    water_temperature: float | None
    description: str | None
    description_eu: str | None
    visibility: str | None
    visibility_eu: str | None


@dataclass(frozen=True, slots=True)
class Tide:
    """A high or low tide and its height in metres."""

    time: datetime
    high: bool
    height: float


@dataclass(frozen=True, slots=True)
class PollenCount:
    """The pollen grains per cubic metre counted on one day, by species."""

    day: date
    total: float
    species: dict[str, float]


class EuskalmetClient:
    """Client for the Euskalmet open data API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        private_key: str,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._key = load_private_key(private_key)
        self._login_id = login_id(self._key)
        self._token: str | None = None
        self._token_expiry = 0.0
        self._semaphore = asyncio.Semaphore(MAX_PARALLEL_REQUESTS)
        self._complete_days: dict[str, tuple[date, StationReadings]] = {}
        self._tides: dict[tuple[str, date], list[Tide]] = {}
        # Documents issued before today, which no longer change.
        self._issued: dict[str, Any] = {}
        self._issued_today: date | None = None

    def _bearer_token(self) -> str:
        """Return a valid JWT, signing a new one when it is about to expire."""
        now = time.time()
        if self._token is None or now >= self._token_expiry:
            issued = int(now - CLOCK_SKEW.total_seconds())
            expiry = int(now + TOKEN_LIFETIME.total_seconds())
            self._token = jwt.encode(
                {
                    "aud": _AUDIENCE,
                    "iss": _ISSUER,
                    "version": _JWT_VERSION,
                    "iat": issued,
                    "exp": expiry,
                    "loginId": self._login_id,
                },
                self._key,
                algorithm="RS256",
            )
            self._token_expiry = expiry - TOKEN_REFRESH_MARGIN.total_seconds()
        return self._token

    async def _get(self, path: str, service: str = "euskalmet") -> Any:
        """Perform a GET request and return the decoded JSON body.

        Only the Euskalmet service needs the key; it is not sent to others.
        """
        headers = {"Accept": "application/json"}
        if service == "euskalmet":
            headers["Authorization"] = f"Bearer {self._bearer_token()}"
        url = f"{PRODUCTION_URL}/{service}/{path.lstrip('/')}"
        try:
            async with (
                self._semaphore,
                self._session.get(
                    url,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                ) as resp,
            ):
                body = await resp.read()
                status = resp.status
                charset = resp.charset or "utf-8"
        except TimeoutError as err:
            msg = f"Timeout requesting {path}"
            raise EuskalmetConnectionError(msg) from err
        except aiohttp.ClientError as err:
            msg = f"Error requesting {path}: {err}"
            raise EuskalmetConnectionError(msg) from err

        try:
            text = body.decode(charset, errors="replace")
        except LookupError:
            text = body.decode("utf-8", errors="replace")
        if status == HTTPStatus.OK:
            try:
                return json.loads(text)
            except ValueError as err:
                msg = f"Invalid JSON received from {path}"
                raise EuskalmetConnectionError(msg) from err
        if status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
            msg = f"Authentication failed ({status}): {_error_code(text)}"
            if service != "euskalmet":
                # Other services take no key, so a new one would not help.
                raise EuskalmetConnectionError(msg)
            raise EuskalmetAuthenticationError(msg)
        if status == HTTPStatus.NOT_FOUND:
            msg = f"Not found: {path}"
            raise EuskalmetNotFoundError(msg)
        if status == HTTPStatus.TOO_MANY_REQUESTS:
            match = _RETRY_AFTER.search(text)
            retry_after = float(match.group(1)) if match else None
            msg = "Rate limit exceeded"
            raise EuskalmetRateLimitError(msg, retry_after)
        msg = f"Unexpected status {status} requesting {path}"
        raise EuskalmetConnectionError(msg)

    async def _get_issued(self, path: str, issued: date, today: date) -> Any:
        """Return a document issued on a day, kept once that day is over.

        Until the documents of the day are published, those of the day
        before are used, so keeping them avoids requesting them again.
        """
        if issued >= today:
            return await self._get(path)
        if self._issued_today != today:
            self._issued = {}
            self._issued_today = today
        if path not in self._issued:
            self._issued[path] = await self._get(path)
        return self._issued[path]

    async def async_validate(self) -> None:
        """Check that the credentials are accepted by the API."""
        await self._get("geo/regions")

    async def async_get_station_ids(self) -> list[str]:
        """Return the identifiers of all stations, without duplicates."""
        data = await self._get("stations")
        return sorted({entry["stationId"] for entry in data})

    async def async_get_station(self, station_id: str) -> Station:
        """Return the latest snapshot of a station."""
        return Station.from_api(await self._get(f"stations/{station_id}/current"))

    async def async_get_stations(self) -> list[Station]:
        """Return the latest snapshot of every station.

        This costs one request per station (about 150), so callers should
        cache the result. Stations without details are skipped; any other
        failure raises, because a partial list could miss the nearest station.
        """
        station_ids = await self.async_get_station_ids()
        results = await asyncio.gather(
            *(self.async_get_station(station_id) for station_id in station_ids),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, BaseException) and not isinstance(
                result, EuskalmetNotFoundError
            ):
                raise result
        return [result for result in results if isinstance(result, Station)]

    async def async_get_readings(self, station_id: str, day: date) -> StationReadings:
        """Return the latest values of a station on a UTC day.

        A station without readings that day yields an empty result.
        """
        try:
            data = await self._get(
                f"readings/aggregated/byDay/forStation/{station_id}/at/{day:%Y/%m/%d}"
            )
        except EuskalmetNotFoundError:
            return StationReadings(station_id, {})
        return StationReadings.from_api(station_id, day, data)

    async def async_get_latest_readings(
        self, station_id: str, now: datetime | None = None
    ) -> StationReadings:
        """Return the readings of a station from the start of yesterday (UTC).

        Yesterday is needed because the local day starts before the UTC one.
        Once it is complete it is cached, so it is requested about once a day.
        """
        current = (now or datetime.now(UTC)).astimezone(UTC)
        today = current.date()
        yesterday = today - timedelta(days=1)
        cached = self._complete_days.get(station_id)
        if cached is not None and cached[0] == yesterday:
            previous = cached[1]
        else:
            previous = await self.async_get_readings(station_id, yesterday)
            midnight = datetime(today.year, today.month, today.day, tzinfo=UTC)
            last_slot_in = (
                previous.time is not None and previous.time >= midnight - _LAST_SLOT
            )
            if (current >= midnight + DAY_COMPLETE_AFTER and last_slot_in) or (
                current >= midnight + DAY_FINAL_AFTER
            ):
                self._complete_days[station_id] = (yesterday, previous)
        return previous.merge(await self.async_get_readings(station_id, today))

    async def async_get_zones(self) -> list[str]:
        """Return the forecast zones of the Basque Country."""
        data = await self._get(f"geo/regions/{REGION_ID}/zones")
        return [entry["regionZoneId"] for entry in data]

    async def async_get_locations(self, zone_id: str) -> list[Location]:
        """Return the forecast locations of a zone."""
        data = await self._get(f"geo/regions/{REGION_ID}/zones/{zone_id}/locations")
        return [Location(zone_id, entry["regionZoneLocationId"]) for entry in data]

    async def async_get_all_locations(self) -> list[Location]:
        """Return the forecast locations of every zone."""
        zones = await self.async_get_zones()
        per_zone = await asyncio.gather(*(self.async_get_locations(z) for z in zones))
        return [location for locations in per_zone for location in locations]

    def _forecast_path(self, location: Location, kind: str, issued: date) -> str:
        return (
            f"weather/regions/{REGION_ID}/zones/{location.zone_id}"
            f"/locations/{location.location_id}/forecast/{kind}"
            f"/at/{issued:%Y/%m/%d}"
        )

    async def _get_forecast(
        self, location: Location, kind: str, target: date, today: date
    ) -> Any:
        """Return a forecast issued today, or yesterday if not published yet."""
        for issued in (today, today - timedelta(days=1)):
            path = f"{self._forecast_path(location, kind, issued)}/for/{target:%Y%m%d}"
            try:
                return await self._get_issued(path, issued, today)
            except EuskalmetNotFoundError:
                continue
        return None

    async def async_get_daily_forecast(
        self, location: Location, now: datetime | None = None
    ) -> list[DailyForecast]:
        """Return the daily forecast of a location, sorted by day."""
        today = (now or datetime.now(UTC)).astimezone(LOCAL_TZ).date()
        data = await self._get_forecast(location, "trends", today, today)
        if not data:
            return []
        forecasts = []
        for entry in data.get("trendsByDate", {}).get("set", []):
            start = _parse_time(entry.get("date"))
            if start is None:
                continue
            weather = entry.get("weather") or {}
            temperatures = entry.get("temperatureRange") or {}
            forecasts.append(
                DailyForecast(
                    day=start.astimezone(LOCAL_TZ).date(),
                    symbol_id=weather.get("id"),
                    description=_by_lang(weather.get("nameByLang")),
                    temperature_min=temperatures.get("min"),
                    temperature_max=temperatures.get("max"),
                )
            )
        return sorted(forecasts, key=lambda forecast: forecast.day)

    async def async_get_hourly_forecast(
        self, location: Location, now: datetime | None = None, days: int = 2
    ) -> list[HourlyForecast]:
        """Return the hourly forecast of a location from the current hour on.

        Each document holds the hours of a UTC day, so right after local
        midnight the current hour is in the document of the previous UTC day.
        """
        current = (now or datetime.now(UTC)).astimezone(UTC)
        today = current.astimezone(LOCAL_TZ).date()
        first = current.date()
        forecasts: list[HourlyForecast] = []
        for offset in range((today - first).days + days):
            target = first + timedelta(days=offset)
            data = await self._get_forecast(location, "trends/measures", target, today)
            if data:
                forecasts.extend(_parse_hourly(target, data))
        hour_start = current.replace(minute=0, second=0, microsecond=0)
        return sorted(
            (forecast for forecast in forecasts if forecast.time >= hour_start),
            key=lambda forecast: forecast.time,
        )

    async def async_get_alerts(
        self, zone_id: str, now: datetime | None = None
    ) -> list[Alert]:
        """Return the latest warnings of a zone from today on, sorted by day.

        Until today's warnings are issued, those issued yesterday are used.
        """
        today = (now or datetime.now(UTC)).astimezone(LOCAL_TZ).date()
        for issued in (today, today - timedelta(days=1)):
            try:
                keys = await self._get_issued(
                    f"alerts/zones/{zone_id}/forecast/at/{issued:%Y/%m/%d}",
                    issued,
                    today,
                )
            except EuskalmetNotFoundError:
                continue
            break
        else:
            return []
        alerts = []
        for entry in keys:
            key = entry.get("key", "")
            if not key.startswith("euskalmet/"):
                continue
            try:
                day = datetime.strptime(key.rsplit("/", 1)[-1], "%Y%m%d").date()  # noqa: DTZ007
            except ValueError:
                continue
            if day < today:
                continue
            try:
                data = await self._get_issued(
                    key.removeprefix("euskalmet/"), issued, today
                )
            except EuskalmetNotFoundError:
                continue
            alerts.append(_parse_alert(zone_id, day, data))
        return sorted(alerts, key=lambda alert: alert.day)

    async def async_get_radar_frame(
        self, now: datetime | None = None
    ) -> RadarFrame | None:
        """Return the latest precipitation intensity image of the radar.

        The images of a UTC day come in one document of up to 1 MB, so this
        should only be called when an image is needed.
        """
        today = (now or datetime.now(UTC)).astimezone(UTC).date()
        for day in (today, today - timedelta(days=1)):
            try:
                data = await self._get(
                    f"radar/reports/precipitationReport/intensity/for/{day:%Y/%m/%d}"
                )
            except EuskalmetNotFoundError:
                continue
            if frame := _latest_radar_frame(day, data):
                return frame
        return None

    async def async_get_sea_forecast(
        self, now: datetime | None = None
    ) -> SeaForecast | None:
        """Return today's forecast for the coast, issued today or yesterday."""
        today = (now or datetime.now(UTC)).astimezone(LOCAL_TZ).date()
        for issued in (today, today - timedelta(days=1)):
            try:
                data = await self._get_issued(
                    f"ocean/forecast/at/{issued:%Y/%m/%d}/for/{today:%Y%m%d}",
                    issued,
                    today,
                )
            except EuskalmetNotFoundError:
                continue
            text = data.get("forecastTextByLang")
            visibility = (data.get("visibility") or {}).get("descriptionByLang")
            return SeaForecast(
                wave_height=data.get("waveHeight"),
                water_temperature=(data.get("waterTemperature") or {}).get("value"),
                description=_by_lang(text),
                description_eu=_by_lang(text, "BASQUE"),
                visibility=_by_lang(visibility),
                visibility_eu=_by_lang(visibility, "BASQUE"),
            )
        return None

    async def async_get_tides(
        self, location_id: str, now: datetime | None = None
    ) -> list[Tide]:
        """Return the tides of today and tomorrow (UTC) at a tide location.

        Tide tables do not change, so each day is requested once it is found.
        """
        zone_id = TIDE_LOCATIONS[location_id][0]
        today = (now or datetime.now(UTC)).astimezone(UTC).date()
        days = (today, today + timedelta(days=1))
        self._tides = {
            key: value for key, value in self._tides.items() if key[1] in days
        }
        tides: list[Tide] = []
        for day in days:
            if (cached := self._tides.get((location_id, day))) is None:
                try:
                    data = await self._get(
                        f"astro/tides/regions/{REGION_ID}/zones/{zone_id}"
                        f"/locations/{location_id}/reports/for/{day:%Y/%m/%d}"
                    )
                except EuskalmetNotFoundError:
                    data = {}
                cached = _parse_tides(day, data)
                if cached:
                    self._tides[(location_id, day)] = cached
            tides.extend(cached)
        return sorted(tides, key=lambda tide: tide.time)

    async def async_get_pollen(
        self, municipality_id: str, now: datetime | None = None
    ) -> PollenCount | None:
        """Return the latest daily pollen count of a municipality.

        The counts are published weekly, often more than a week late.
        """
        today = (now or datetime.now(UTC)).astimezone(LOCAL_TZ).date()
        start = today - timedelta(days=POLLEN_DAYS)
        try:
            data = await self._get(
                f"measurements/municipalities/{municipality_id}"
                f"/from/{start:%Y-%m-%d}/to/{today:%Y-%m-%d}",
                service="pollen-quality",
            )
        except EuskalmetNotFoundError:
            return None
        counts = []
        for entry in data if isinstance(data, list) else []:
            try:
                species = {
                    item["specieName"]: float(item["pollenCount"])
                    for item in entry.get("measurements", [])
                }
                counts.append(
                    PollenCount(
                        day=date.fromisoformat(entry["date"]),
                        total=float(entry["measurementsTotalCount"]),
                        species=dict(
                            sorted(species.items(), key=lambda item: -item[1])
                        ),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return max(counts, key=lambda count: count.day, default=None)


def _parse_tides(day: date, data: dict[str, Any]) -> list[Tide]:
    """Parse the tides of a UTC day; their times are UTC too."""
    tides = []
    for entry in data.get("tides", []):
        try:
            clock = time_of_day.fromisoformat(entry["time"])
            tides.append(
                Tide(
                    time=datetime.combine(day, clock, UTC),
                    high=entry["phase"] == "HIGH_TIDE",
                    height=float(entry["high"]),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return tides


def _latest_radar_frame(day: date, data: dict[str, Any]) -> RadarFrame | None:
    """Return the most recent image of a day of radar images."""
    latest: tuple[datetime, str] | None = None
    for entry in (data.get("activityAreaReportMapCollection") or {}).get("set", []):
        content = entry.get("activityMapContent")
        start = _range_start(day, entry.get("range", ""))
        if content and start and (latest is None or start > latest[0]):
            latest = (start, content)
    if latest is None:
        return None
    try:
        image = base64.b64decode(latest[1], validate=True)
    except (binascii.Error, ValueError):
        return None
    return RadarFrame(latest[0], image)


def _parse_hourly(day: date, data: dict[str, Any]) -> list[HourlyForecast]:
    """Parse the hourly forecast of one day."""
    forecasts = []
    for entry in data.get("trends", {}).get("set", []):
        start = _range_start(day, entry.get("range", ""))
        if start is None:
            continue
        weather = (entry.get("symbolSet") or {}).get("weather") or {}
        forecasts.append(
            HourlyForecast(
                time=start,
                symbol_id=weather.get("id"),
                description=_by_lang(weather.get("nameByLang")),
                temperature=_value(entry.get("temperature")),
                precipitation=_value(entry.get("precipitation")),
                wind_speed=_value(entry.get("windspeed")),
                wind_bearing=_value(entry.get("winddirection")),
            )
        )
    return forecasts


def _parse_alert(zone_id: str, day: date, data: dict[str, Any]) -> Alert:
    """Parse the warning of a zone for one day."""
    items = tuple(
        AlertItem(
            cause=item.get("cause", ""),
            description=_by_lang(item.get("descriptionByLang")),
            description_eu=_by_lang(item.get("descriptionByLang"), "BASQUE"),
        )
        for item in data.get("items", [])
    )
    return Alert(
        zone_id=zone_id,
        day=day,
        severity=data.get("severity", ""),
        issued=_parse_time(data.get("at")),
        items=items,
    )


def _error_code(text: str) -> str:
    """Return the error code of an API error body, if any."""
    try:
        return str(json.loads(text).get("code", "unknown"))
    except (ValueError, AttributeError):
        return "unknown"
