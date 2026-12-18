"""Tests for the Euskalmet API client."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import aiohttp
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.euskalmet_opendata.api import (
    PRODUCTION_URL,
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetConnectionError,
    EuskalmetInvalidKeyError,
    EuskalmetNotFoundError,
    EuskalmetRateLimitError,
    Location,
    PollenCount,
    RadarFrame,
    SeaForecast,
    Tide,
    keccak256,
    load_private_key,
    login_id,
)

from .conftest import load_fixture

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

BASE = f"{PRODUCTION_URL}/euskalmet"
LATIN1 = "application/json;charset=ISO-8859-1"
NOW = datetime(2026, 12, 10, 6, 33, tzinfo=UTC)
BILBAO = Location("great_bilbao", "bilbao")
FORECAST = (
    f"{BASE}/weather/regions/basque_country/zones/great_bilbao/locations/bilbao"
    "/forecast"
)


def _reply(
    mock: AiohttpClientMocker,
    url: str | re.Pattern[str],
    payload: Any,
    status: int = 200,
) -> None:
    """Register a latin-1 encoded JSON response, as the API sends them."""
    body = json.dumps(payload, ensure_ascii=False).encode("latin-1")
    mock.get(url, status=status, content=body, headers={"Content-Type": LATIN1})


def _headers(mock: AiohttpClientMocker) -> list[dict[str, str]]:
    """Return the headers of every request made so far."""
    return [call[3] for call in mock.mock_calls]


@pytest.fixture
def mock_api() -> AiohttpClientMocker:
    """Intercept HTTP requests."""
    return AiohttpClientMocker()


@pytest.fixture
async def session(
    mock_api: AiohttpClientMocker,
) -> AsyncIterator[aiohttp.ClientSession]:
    """Return an HTTP session bound to the request mocker."""
    client_session = mock_api.create_session(asyncio.get_running_loop())
    yield client_session
    await client_session.close()


@pytest.fixture
def client(session: aiohttp.ClientSession, private_key_pem: str) -> EuskalmetClient:
    """Return a client signed with a throwaway key."""
    return EuskalmetClient(session, private_key_pem)


def test_load_private_key_formats(private_key_pem: str) -> None:
    """The key is accepted as PEM, bare base64, on one line or escaped."""
    body = "".join(private_key_pem.strip().splitlines()[1:-1])
    escaped = private_key_pem.replace("\n", "\\n")
    one_line = private_key_pem.replace("\n", " ")
    expected = login_id(load_private_key(private_key_pem))
    assert login_id(load_private_key(body)) == expected
    assert login_id(load_private_key(escaped)) == expected
    assert login_id(load_private_key(one_line)) == expected
    assert login_id(load_private_key(f"  {body[:40]}\n{body[40:]}  ")) == expected


@pytest.mark.parametrize("raw", ["", "not a key", "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A"])
def test_load_private_key_invalid(raw: str) -> None:
    """Text that is not a private key is rejected."""
    with pytest.raises(EuskalmetInvalidKeyError):
        load_private_key(raw)


def test_load_private_key_not_rsa() -> None:
    """Only RSA keys can sign the RS256 tokens the API expects."""
    pem = (
        ec.generate_private_key(ec.SECP256R1())
        .private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        .decode()
    )
    with pytest.raises(EuskalmetInvalidKeyError):
        load_private_key(pem)


@pytest.mark.parametrize(
    ("size", "digest"),
    [
        (0, "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"),
        (1, "bc36789e7a1e281436464229828f817d6612f7b477d66591ff96a9e064bcc98a"),
        (135, "cbdfd9dee5faad3818d6b06f95a219fd290b0e1706f6a82e5a595b9ce9faca62"),
        (136, "7ce759f1ab7f9ce437719970c26b0a66ff11fe3e38e17df89cf5d29c7d7f807e"),
        (137, "ac73d4fae68b8453f764007c1a20ce95994187861f0c3227a3a8e99a73a3b1db"),
        (272, "fdf2ec49e749960d3c8521a0219af8d03e30e2b3bf19bd16150ee0eaf133d66e"),
        (1000, "aca79e4146e30eb1c733f6d6060d72471c36ea4e01ebf45d7f4916249c2bbd82"),
    ],
)
def test_keccak256(size: int, digest: str) -> None:
    """Keccak-256 matches reference digests around the 136-byte block size."""
    data = bytes(range(256)) * 4
    assert keccak256(data[:size]) == digest


def test_login_id_uses_keccak(private_key_pem: str) -> None:
    """The login id is Keccak-256 (not SHA3-256) of the DER public key."""
    key = load_private_key(private_key_pem)
    der = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    assert login_id(key) == keccak256(der)
    assert login_id(key) != hashlib.sha3_256(der).hexdigest()


async def test_token_claims_and_reuse(
    client: EuskalmetClient, mock_api: AiohttpClientMocker, private_key_pem: str
) -> None:
    """Requests carry a documented RS256 JWT that is reused until it expires."""
    _reply(mock_api, f"{BASE}/geo/regions", [])
    await client.async_validate()
    await client.async_validate()

    tokens = [headers["Authorization"] for headers in _headers(mock_api)]
    assert tokens[0] == tokens[1]
    assert tokens[0].startswith("Bearer ")

    key = load_private_key(private_key_pem)
    claims = jwt.decode(
        tokens[0].removeprefix("Bearer "),
        key.public_key(),
        algorithms=["RS256"],
        audience="met01.apikey",
    )
    assert claims["version"] == "1.0.0"
    assert claims["iss"] == "ha-euskalmet-opendata"
    assert claims["loginId"] == login_id(key)
    assert claims["exp"] - claims["iat"] == 3600 + 60


async def test_token_is_renewed_before_expiry(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """A new token is signed once the current one is close to expiring."""
    _reply(mock_api, f"{BASE}/geo/regions", [])
    with patch("custom_components.euskalmet_opendata.api.time.time") as now:
        now.return_value = 1_000_000.0
        await client.async_validate()
        now.return_value = 1_000_000.0 + 3600 - 60
        await client.async_validate()
    first, second = _headers(mock_api)
    assert first["Authorization"] != second["Authorization"]


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, {"code": "NULL_JWT_BEARER"}, EuskalmetAuthenticationError),
        (403, {"code": "NOT_EXISTING_LOGIN"}, EuskalmetAuthenticationError),
        (404, {"code": 404}, EuskalmetNotFoundError),
        (500, {"code": 500}, EuskalmetConnectionError),
        (503, "Service Unavailable", EuskalmetConnectionError),
    ],
)
async def test_http_errors(
    client: EuskalmetClient,
    mock_api: AiohttpClientMocker,
    status: int,
    body: Any,
    error: type[Exception],
) -> None:
    """HTTP errors are mapped to client exceptions."""
    _reply(mock_api, f"{BASE}/geo/regions", body, status=status)
    with pytest.raises(error):
        await client.async_validate()


async def test_rate_limit(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """HTTP 429 exposes how long the API asked to wait."""
    message = (
        "Rate limit of 400 requests per 120 seconds exceeded. "
        "Please wait 3 seconds before retrying."
    )
    _reply(mock_api, f"{BASE}/geo/regions", {"code": 429, "message": message}, 429)
    with pytest.raises(EuskalmetRateLimitError) as err:
        await client.async_validate()
    assert err.value.retry_after == 3


@pytest.mark.parametrize(
    "exception", [TimeoutError(), aiohttp.ClientConnectionError("refused")]
)
async def test_connection_errors(
    client: EuskalmetClient, mock_api: AiohttpClientMocker, exception: Exception
) -> None:
    """Network failures raise a connection error."""
    mock_api.get(f"{BASE}/geo/regions", exc=exception)
    with pytest.raises(EuskalmetConnectionError):
        await client.async_validate()


async def test_invalid_json(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """A body that is not JSON raises a connection error."""
    mock_api.get(
        f"{BASE}/geo/regions", content=b"<html>", headers={"Content-Type": LATIN1}
    )
    with pytest.raises(EuskalmetConnectionError):
        await client.async_validate()


async def test_station_ids_are_deduplicated(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """The list repeats stations once per snapshot."""
    _reply(mock_api, f"{BASE}/stations", load_fixture("stations.json"))
    assert await client.async_get_station_ids() == ["C039", "C03A", "C0B0"]


async def test_get_stations(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Station details are parsed, and failing stations are skipped."""
    _reply(mock_api, f"{BASE}/stations", load_fixture("stations.json"))
    _reply(mock_api, f"{BASE}/stations/C039/current", load_fixture("station_C039.json"))
    _reply(mock_api, f"{BASE}/stations/C03A/current", {"code": 404}, status=404)
    _reply(mock_api, f"{BASE}/stations/C0B0/current", load_fixture("station_C0B0.json"))

    stations = {
        station.station_id: station for station in await client.async_get_stations()
    }

    assert set(stations) == {"C039", "C0B0"}
    deusto = stations["C039"]
    assert deusto.name == "Deusto"
    assert deusto.municipality == "Bilbao"
    assert deusto.province == "Bizkaia"
    assert deusto.station_type == "METEOROLOGICAL"
    assert deusto.latitude == pytest.approx(43.2834)
    assert deusto.longitude == pytest.approx(-2.96791)
    assert deusto.altitude == 3


async def test_get_stations_partial_failure(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """A station that fails for another reason than 404 fails the list."""
    _reply(mock_api, f"{BASE}/stations", load_fixture("stations.json"))
    _reply(mock_api, f"{BASE}/stations/C039/current", load_fixture("station_C039.json"))
    _reply(mock_api, f"{BASE}/stations/C03A/current", {}, status=500)
    _reply(mock_api, f"{BASE}/stations/C0B0/current", load_fixture("station_C0B0.json"))
    with pytest.raises(EuskalmetConnectionError):
        await client.async_get_stations()


async def test_get_stations_auth_error(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """An authentication failure is not hidden by skipping stations."""
    _reply(mock_api, f"{BASE}/stations", load_fixture("stations.json"))
    for station_id in ("C039", "C03A", "C0B0"):
        _reply(mock_api, f"{BASE}/stations/{station_id}/current", {}, status=403)
    with pytest.raises(EuskalmetAuthenticationError):
        await client.async_get_stations()


async def test_readings_ignore_unmeasured_slots(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Trailing zero-filled slots are not reported as measurements."""
    _reply(
        mock_api,
        f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/10",
        load_fixture("readings_C03A.json"),
    )
    _reply(
        mock_api,
        f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/09",
        {"code": 404},
        status=404,
    )
    readings = await client.async_get_latest_readings("C03A", NOW)

    expected_time = datetime(2026, 12, 10, 6, 0, tzinfo=UTC)
    assert readings.time == expected_time
    values = {key: m.value for key, m in readings.measurements.items()}
    assert values == {
        "measuresForAir/temperature": 8.39,
        "measuresForAir/humidity": 101.0,
        "measuresForAtmosphere/pressure": 1030.0,
        "measuresForSun/irradiance": 1.53,
        "measuresForWater/precipitation": 0.0,
        "measuresForWind/mean_speed": 3.37,
        "measuresForWind/max_speed": 4.9,
        "measuresForWind/mean_direction": 135.0,
    }
    assert all(m.time == expected_time for m in readings.measurements.values())
    assert readings.measurements["measuresForAir/temperature"].sensor_id == "R0BB"


async def test_readings_fall_back_to_yesterday(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Right after midnight UTC, the previous day's readings are used."""
    _reply(
        mock_api,
        f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/11",
        {"code": 404},
        status=404,
    )
    _reply(
        mock_api,
        f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/10",
        load_fixture("readings_C03A.json"),
    )
    readings = await client.async_get_latest_readings(
        "C03A", datetime(2026, 12, 11, 0, 5, tzinfo=UTC)
    )
    assert readings.time == datetime(2026, 12, 10, 6, 0, tzinfo=UTC)


async def test_readings_join_yesterday_once_complete(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Yesterday's readings are joined to today's and fetched once complete."""
    yesterday = f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/10"
    today = f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/11"
    _reply(mock_api, yesterday, load_fixture("readings_C03A.json"))
    _reply(mock_api, today, load_fixture("readings_C03A.json"))

    def calls(url: str) -> int:
        return sum(1 for call in mock_api.mock_calls if str(call[1]) == url)

    early = datetime(2026, 12, 11, 0, 10, tzinfo=UTC)
    await client.async_get_latest_readings("C03A", early)
    await client.async_get_latest_readings("C03A", early)
    assert calls(yesterday) == 2

    later = datetime(2026, 12, 11, 6, 33, tzinfo=UTC)
    await client.async_get_latest_readings("C03A", later)
    readings = await client.async_get_latest_readings("C03A", later)
    assert calls(yesterday) == 3
    assert calls(today) == 4

    assert readings.time == datetime(2026, 12, 11, 6, 0, tzinfo=UTC)
    temperature = readings.series["measuresForAir/temperature"]
    assert temperature[0][0] == datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
    assert temperature[-1][0] == datetime(2026, 12, 11, 6, 0, tzinfo=UTC)
    assert len(temperature) == 2 * 37
    since = readings.since(
        "measuresForAir/temperature", datetime(2026, 12, 11, 5, 0, tzinfo=UTC)
    )
    assert [point[0].hour for point in since] == [5] * 6 + [6]
    assert readings.since("measuresForWind/unknown", early) == ()


async def test_readings_empty(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """A station without readings, or with only placeholders, is empty."""
    placeholders = json.loads(json.dumps(load_fixture("readings_C03A.json")))
    for item in placeholders["items"]:
        for reading in item["readings"]:
            reading["values"] = [0.0 for _ in reading["values"]]
    url = f"{BASE}/readings/aggregated/byDay/forStation/C039/at/2026/12/10"
    _reply(mock_api, url, placeholders)
    _reply(
        mock_api,
        f"{BASE}/readings/aggregated/byDay/forStation/C039/at/2026/12/09",
        {"code": 404},
        status=404,
    )
    readings = await client.async_get_latest_readings("C039", NOW)
    assert readings.measurements == {}
    assert readings.time is None


async def test_readings_keep_first_sensor(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """When two sensors report the same measure, the first one listed wins."""
    data = json.loads(json.dumps(load_fixture("readings_C03A.json")))
    temperature = next(
        item for item in data["items"] if item["measureId"] == "temperature"
    )
    duplicate = json.loads(json.dumps(temperature)) | {"sensorId": "SECOND"}
    data["items"].append(duplicate)
    _reply(
        mock_api,
        f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/10",
        data,
    )
    readings = await client.async_get_readings("C03A", date(2026, 12, 10))
    assert readings.measurements["measuresForAir/temperature"].sensor_id == "R0BB"


async def test_locations(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Locations are listed per zone and named after their identifier."""
    zones = f"{BASE}/geo/regions/basque_country/zones"
    _reply(mock_api, zones, load_fixture("zones.json"))
    for zone in load_fixture("zones.json"):
        payload = (
            load_fixture("locations_great_bilbao.json")
            if zone["regionZoneId"] == "great_bilbao"
            else []
        )
        _reply(mock_api, f"{zones}/{zone['regionZoneId']}/locations", payload)

    locations = await client.async_get_all_locations()
    assert [location.location_id for location in locations] == [
        "barakaldo",
        "bilbao",
        "erandio",
        "getxo",
        "leioa",
        "portugalete",
        "sestao",
    ]
    assert locations[0].display_name == "Barakaldo"
    assert Location("x", "vitoria_gasteiz").display_name == "Vitoria Gasteiz"


@pytest.mark.parametrize(
    ("location_id", "name"),
    [
        ("abadino", "Abadiño"),
        ("onati", "Oñati"),
        ("guenes", "Güeñes"),
        ("gasteiz", "Vitoria-Gasteiz"),
        ("cintruenigo", "Cintruénigo"),
        ("bilbao", "Bilbao"),
        ("donibane_garazi", "Donibane Garazi"),
    ],
)
def test_location_official_name(location_id: str, name: str) -> None:
    """Locations show their official name, with accents and both languages."""
    assert Location("x", location_id).display_name == name


async def test_daily_forecast(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Daily trends are converted to local days and sorted."""
    _reply(
        mock_api,
        f"{FORECAST}/trends/at/2026/12/10/for/20261210",
        load_fixture("forecast_trends.json"),
    )
    days = await client.async_get_daily_forecast(BILBAO, NOW)

    assert [forecast.day for forecast in days] == [
        date(2026, 12, day) for day in range(10, 17)
    ]
    today = days[0]
    assert today.symbol_id == "04"
    assert today.description == "Muy nuboso"
    assert today.temperature_min == 6.8
    assert today.temperature_max == 10.9


async def test_daily_forecast_uses_yesterday_issue(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Before today's forecast is published, yesterday's issue is used and kept."""
    _reply(mock_api, f"{FORECAST}/trends/at/2026/12/10/for/20261210", {}, status=404)
    _reply(
        mock_api,
        f"{FORECAST}/trends/at/2026/12/09/for/20261210",
        load_fixture("forecast_trends.json"),
    )
    assert len(await client.async_get_daily_forecast(BILBAO, NOW)) == 7
    assert len(await client.async_get_daily_forecast(BILBAO, NOW)) == 7
    # Today's issue is asked for again; yesterday's no longer changes.
    assert mock_api.call_count == 3
    # On the next day the kept documents are dropped.
    next_day = NOW + timedelta(days=1)
    _reply(mock_api, f"{FORECAST}/trends/at/2026/12/11/for/20261211", {}, status=404)
    _reply(mock_api, f"{FORECAST}/trends/at/2026/12/10/for/20261211", {}, status=404)
    assert await client.async_get_daily_forecast(BILBAO, next_day) == []


async def test_daily_forecast_unavailable(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Without any published forecast, the result is empty."""
    _reply(mock_api, re.compile(rf"{re.escape(FORECAST)}/trends/.*"), {}, status=404)
    assert await client.async_get_daily_forecast(BILBAO, NOW) == []


async def test_hourly_forecast(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Hourly trends start at the current UTC hour and are sorted."""
    _reply(
        mock_api,
        f"{FORECAST}/trends/measures/at/2026/12/10/for/20261210",
        load_fixture("forecast_hourly_today.json"),
    )
    _reply(
        mock_api,
        f"{FORECAST}/trends/measures/at/2026/12/10/for/20261211",
        load_fixture("forecast_hourly_tomorrow.json"),
    )
    hours = await client.async_get_hourly_forecast(BILBAO, NOW)

    assert len(hours) == 18 + 24
    assert hours[0].time == datetime(2026, 12, 10, 6, 0, tzinfo=UTC)
    assert hours[-1].time == datetime(2026, 12, 11, 23, 0, tzinfo=UTC)
    first = hours[0]
    assert first.temperature == 8.1
    assert first.precipitation == 0.0
    assert first.wind_speed == 1.8
    assert first.wind_bearing == 213.0
    assert first.symbol_id == "04"
    assert first.description == "Muy nuboso"


async def test_hourly_forecast_after_local_midnight(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Right after local midnight the current hour comes from the UTC day before."""
    for day in ("20261210", "20261211", "20261212"):
        _reply(
            mock_api,
            f"{FORECAST}/trends/measures/at/2026/12/11/for/{day}",
            load_fixture("forecast_hourly_today.json"),
        )
    # 00:30 local time on 11 December is 23:30 UTC on 10 December.
    now = datetime(2026, 12, 10, 23, 30, tzinfo=UTC)
    hours = await client.async_get_hourly_forecast(BILBAO, now)
    assert hours[0].time == datetime(2026, 12, 10, 23, 0, tzinfo=UTC)
    assert mock_api.call_count == 3


async def test_alerts(client: EuskalmetClient, mock_api: AiohttpClientMocker) -> None:
    """Warnings of a zone are fetched for every listed day."""
    zone = f"{BASE}/alerts/zones/SEA/forecast/at/2026/12/10"
    keys = [
        {"key": "euskalmet/alerts/zones/SEA/forecast/at/2026/12/10/for/20261210"},
        {"key": "euskalmet/alerts/zones/SEA/forecast/at/2026/12/10/for/20261211"},
    ]
    _reply(mock_api, zone, keys)
    _reply(mock_api, f"{zone}/for/20261210", load_fixture("alert_sea.json"))
    _reply(mock_api, f"{zone}/for/20261211", {}, status=404)

    alerts = await client.async_get_alerts("SEA", NOW)

    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.day == date(2026, 12, 10)
    assert alert.severity == "YELLOW"
    assert alert.is_active
    assert alert.issued == datetime(2022, 10, 19, 15, 3, 17, tzinfo=UTC)
    assert alert.items[0].cause == "SEA_COAST_RISK_GALE"
    assert alert.items[0].description.startswith("- Aviso Amarillo")
    assert alert.items[0].description_eu.startswith("- Abisu Horia")


async def test_alerts_none(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """No warning list, or an empty one, means no warnings."""
    zone = f"{BASE}/alerts/zones/CORE/forecast/at/2026/12/10"
    _reply(mock_api, zone, [])
    assert await client.async_get_alerts("CORE", NOW) == []
    mock_api.clear_requests()
    _reply(mock_api, zone, {}, status=404)
    _reply(mock_api, f"{BASE}/alerts/zones/CORE/forecast/at/2026/12/09", {}, status=404)
    assert await client.async_get_alerts("CORE", NOW) == []


async def test_alerts_issued_yesterday(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Until today's warnings are issued, yesterday's are used from today on."""
    _reply(mock_api, f"{BASE}/alerts/zones/SEA/forecast/at/2026/12/10", {}, status=404)
    zone = f"{BASE}/alerts/zones/SEA/forecast/at/2026/12/09"
    keys = [
        {"key": f"euskalmet/alerts/zones/SEA/forecast/at/2026/12/09/for/{day}"}
        for day in ("20261209", "20261210", "bad")
    ]
    _reply(mock_api, zone, keys)
    _reply(mock_api, f"{zone}/for/20261210", load_fixture("alert_sea.json"))

    alerts = await client.async_get_alerts("SEA", NOW)
    assert await client.async_get_alerts("SEA", NOW) == alerts

    assert [alert.day for alert in alerts] == [date(2026, 12, 10)]
    # The second time only today's list is asked for again.
    assert mock_api.call_count == 4


async def test_incomplete_payloads(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Missing or malformed fields are skipped instead of failing."""
    _reply(
        mock_api,
        f"{BASE}/stations/X001/current",
        {"stationId": "X001", "name": {"SPANISH": "[eu] X"}, "municipality": {}},
    )
    station = await client.async_get_station("X001")
    assert station.name == "X001"
    _reply(
        mock_api,
        f"{BASE}/stations/X002/current",
        {"stationId": "X002", "position": None},
    )
    assert (await client.async_get_station("X002")).latitude is None
    assert station.municipality is None
    assert station.latitude is None
    assert station.longitude is None

    _reply(
        mock_api,
        f"{FORECAST}/trends/at/2026/12/10/for/20261210",
        {"trendsByDate": {"set": [{"weather": {}}]}},
    )
    assert await client.async_get_daily_forecast(BILBAO, NOW) == []

    _reply(
        mock_api,
        f"{FORECAST}/trends/measures/at/2026/12/10/for/20261210",
        {"trends": {"set": [{"range": "unknown", "temperature": {"value": 1}}]}},
    )
    _reply(
        mock_api,
        f"{FORECAST}/trends/measures/at/2026/12/10/for/20261211",
        {"trends": {"set": [{"range": "LocalTime:[10:00:00:000..10:59:59:999]"}]}},
    )
    hours = await client.async_get_hourly_forecast(BILBAO, NOW)
    assert len(hours) == 1
    assert hours[0].temperature is None

    _reply(
        mock_api,
        f"{BASE}/alerts/zones/CORE/forecast/at/2026/12/10",
        [{"key": "other/20261210"}, {}],
    )
    assert await client.async_get_alerts("CORE", NOW) == []

    data = {
        "items": [
            {
                "measureType": "measuresForAir",
                "measureId": "temperature",
                "readings": [
                    {
                        "slots": [{"range": "LocalTime:[01:00:00:000..01:09:59:999]"}],
                        "values": [None],
                    }
                ],
            },
            {
                "measureType": "measuresForAir",
                "measureId": "humidity",
                "readings": [
                    {
                        "slots": [{"range": "LocalTime:[00:00:00:000..00:09:59:999]"}],
                        "values": [80.0],
                    }
                ],
            },
        ]
    }
    _reply(
        mock_api,
        f"{BASE}/readings/aggregated/byDay/forStation/X001/at/2026/12/10",
        data,
    )
    readings = await client.async_get_readings("X001", date(2026, 12, 10))
    assert list(readings.measurements) == ["measuresForAir/humidity"]


async def test_auth_error_with_plain_body(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """An authentication error without a JSON body is still reported."""
    mock_api.get(f"{BASE}/geo/regions", status=401, text="Unauthorized")
    with pytest.raises(EuskalmetAuthenticationError, match="unknown"):
        await client.async_validate()


def _radar_day(*entries: tuple[str, str | None]) -> dict:
    return {
        "reportType": "precipitationReport",
        "activityAreaReportMapCollection": {
            "set": [
                {"range": f"LocalTime:[{start}:00:000..]", "activityMapContent": image}
                for start, image in entries
            ]
        },
    }


async def test_radar_frame(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """The latest image with content is returned with its UTC start time."""
    png = base64.b64encode(b"\x89PNG-latest").decode()
    _reply(
        mock_api,
        f"{BASE}/radar/reports/precipitationReport/intensity/for/2026/12/10",
        _radar_day(("06:10", png), ("05:50", "aW1n"), ("06:20", ""), ("23:50", None)),
    )
    frame = await client.async_get_radar_frame(NOW)
    assert frame == RadarFrame(
        datetime(2026, 12, 10, 6, 10, tzinfo=UTC), b"\x89PNG-latest"
    )


async def test_radar_frame_falls_back_to_yesterday(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Right after midnight UTC the last image of the previous day is used."""
    base = f"{BASE}/radar/reports/precipitationReport/intensity/for"
    _reply(mock_api, f"{base}/2026/12/11", _radar_day(("00:00", None)))
    _reply(mock_api, f"{base}/2026/12/10", _radar_day(("23:50", "aW1n")))
    frame = await client.async_get_radar_frame(datetime(2026, 12, 11, 0, 5, tzinfo=UTC))
    assert frame == RadarFrame(datetime(2026, 12, 10, 23, 50, tzinfo=UTC), b"img")


async def test_radar_frame_missing(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """No image is returned when there are none or they cannot be decoded."""
    base = f"{BASE}/radar/reports/precipitationReport/intensity/for"
    _reply(mock_api, f"{base}/2026/12/10", _radar_day(("06:00", "not base64!")))
    _reply(mock_api, f"{base}/2026/12/09", {"code": 404}, status=404)
    assert await client.async_get_radar_frame(NOW) is None


SEA = {
    "at": "2026-12-10T06:50:23Z",
    "forecastTextByLang": {"SPANISH": "Marejadilla.", "BASQUE": "Itsaskirria."},
    "waterTemperature": {"value": 15.0, "unit": "CELSIUS_DEGREE"},
    "visibility": {
        "min": 4.0,
        "max": 10.0,
        "descriptionByLang": {"SPANISH": "Entre 4 y 10 km", "BASQUE": "[eu] -"},
    },
    "waveHeight": 1.5,
}


async def test_sea_forecast(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Today's forecast for the coast is used when it has been issued."""
    _reply(mock_api, f"{BASE}/ocean/forecast/at/2026/12/10/for/20261210", SEA)
    assert await client.async_get_sea_forecast(NOW) == SeaForecast(
        wave_height=1.5,
        water_temperature=15.0,
        description="Marejadilla.",
        description_eu="Itsaskirria.",
        visibility="Entre 4 y 10 km",
        visibility_eu=None,
    )


async def test_sea_forecast_issued_yesterday(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Before today's issue, yesterday's forecast for today is used."""
    base = f"{BASE}/ocean/forecast/at"
    _reply(mock_api, f"{base}/2026/12/10/for/20261210", {"code": 404}, status=404)
    _reply(mock_api, f"{base}/2026/12/09/for/20261210", {"waveHeight": 2})
    sea = await client.async_get_sea_forecast(NOW)
    assert sea == SeaForecast(2, None, None, None, None, None)


async def test_sea_forecast_missing(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Without any forecast for today, none is returned."""
    base = f"{BASE}/ocean/forecast/at"
    _reply(mock_api, f"{base}/2026/12/10/for/20261210", {"code": 404}, status=404)
    _reply(mock_api, f"{base}/2026/12/09/for/20261210", {"code": 404}, status=404)
    assert await client.async_get_sea_forecast(NOW) is None


async def test_tides(client: EuskalmetClient, mock_api: AiohttpClientMocker) -> None:
    """Tides of today and tomorrow are parsed as UTC and fetched once a day."""
    base = f"{BASE}/astro/tides/regions/basque_country/zones/donostialdea"
    _reply(
        mock_api,
        f"{base}/locations/pasaia/reports/for/2026/12/10",
        {
            "tides": [
                {"phase": "LOW_TIDE", "time": "10:47:00", "high": 1.07},
                {"phase": "HIGH_TIDE", "time": "04:35:00", "high": 4.05},
                {"phase": "HIGH_TIDE", "time": "bad", "high": 1},
                {"phase": "LOW_TIDE"},
            ]
        },
    )
    _reply(
        mock_api,
        f"{base}/locations/pasaia/reports/for/2026/12/11",
        {"code": 404},
        status=404,
    )
    expected = [
        Tide(datetime(2026, 12, 10, 4, 35, tzinfo=UTC), high=True, height=4.05),
        Tide(datetime(2026, 12, 10, 10, 47, tzinfo=UTC), high=False, height=1.07),
    ]
    assert await client.async_get_tides("pasaia", NOW) == expected
    assert await client.async_get_tides("pasaia", NOW) == expected
    # Today's table is kept; the missing one is asked for again.
    assert mock_api.call_count == 3


async def test_pollen(client: EuskalmetClient, mock_api: AiohttpClientMocker) -> None:
    """The latest day is returned, without sending the key to the pollen API."""
    _reply(
        mock_api,
        f"{PRODUCTION_URL}/pollen-quality/measurements/municipalities/020"
        "/from/2026-11-10/to/2026-12-10",
        [
            {
                "date": "2026-11-27",
                "measurementsTotalCount": 3.0,
                "measurements": [{"specieName": "Betula", "pollenCount": 3.0}],
            },
            {
                "date": "2026-11-28",
                "measurementsTotalCount": 14.0,
                "measurements": [
                    {"specieName": "Urticaceae", "pollenCount": 4.0},
                    {"specieName": "Cupress/Taxaceae", "pollenCount": 10.0},
                ],
            },
            {"date": "2026-11-29", "measurements": []},
        ],
    )
    assert await client.async_get_pollen("020", NOW) == PollenCount(
        date(2026, 11, 28), 14.0, {"Cupress/Taxaceae": 10.0, "Urticaceae": 4.0}
    )
    assert "Authorization" not in _headers(mock_api)[0]


async def test_pollen_missing(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Without counts, none is returned."""
    base = f"{PRODUCTION_URL}/pollen-quality/measurements/municipalities"
    _reply(mock_api, f"{base}/059/from/2026-11-10/to/2026-12-10", [])
    _reply(
        mock_api,
        f"{base}/069/from/2026-11-10/to/2026-12-10",
        {"code": 404},
        status=404,
    )
    assert await client.async_get_pollen("059", NOW) is None
    assert await client.async_get_pollen("069", NOW) is None


async def test_pollen_denied(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """The pollen API takes no key, so a refusal is not a key problem."""
    _reply(
        mock_api,
        f"{PRODUCTION_URL}/pollen-quality/measurements/municipalities/020"
        "/from/2026-11-10/to/2026-12-10",
        {},
        status=403,
    )
    with pytest.raises(EuskalmetConnectionError) as err:
        await client.async_get_pollen("020", NOW)
    assert not isinstance(err.value, EuskalmetAuthenticationError)


async def test_unknown_charset(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """A body in an unknown charset is read as UTF-8."""
    mock_api.get(
        f"{BASE}/geo/regions/basque_country/zones",
        content=b'[{"regionZoneId": "coast"}]',
        headers={"Content-Type": "application/json;charset=x-unknown"},
    )
    assert await client.async_get_zones() == ["coast"]


async def test_missing_yesterday_is_asked_again(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """A day without its last readings is asked for again for a few hours."""
    yesterday = f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/10"
    today = f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/11"
    _reply(mock_api, yesterday, {"code": 404}, status=404)
    _reply(mock_api, today, load_fixture("readings_C03A.json"))

    def calls() -> int:
        return sum(1 for call in mock_api.mock_calls if str(call[1]) == yesterday)

    soon = datetime(2026, 12, 11, 1, 0, tzinfo=UTC)
    await client.async_get_latest_readings("C03A", soon)
    await client.async_get_latest_readings("C03A", soon)
    assert calls() == 2
    # The fixture's last slot is at 06:00, so the day is still incomplete.
    mock_api.clear_requests()
    _reply(mock_api, yesterday, load_fixture("readings_C03A.json"))
    _reply(mock_api, today, load_fixture("readings_C03A.json"))
    await client.async_get_latest_readings("C03A", soon)
    await client.async_get_latest_readings("C03A", soon)
    assert calls() == 2
    # After some hours the day is final, whatever arrived.
    final = datetime(2026, 12, 11, 3, 0, tzinfo=UTC)
    await client.async_get_latest_readings("C03A", final)
    await client.async_get_latest_readings("C03A", final)
    assert calls() == 3


async def test_complete_yesterday_is_kept_early(
    client: EuskalmetClient, mock_api: AiohttpClientMocker
) -> None:
    """Once the last slot of yesterday is in, it is not asked for again."""
    yesterday = f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/10"
    today = f"{BASE}/readings/aggregated/byDay/forStation/C03A/at/2026/12/11"
    last_slot = {
        "items": [
            {
                "measureType": "measuresForAir",
                "measureId": "temperature",
                "readings": [
                    {
                        "slots": [{"range": "LocalTime:[23:50:00:000..23:59:59:999]"}],
                        "values": [5.0],
                    }
                ],
            }
        ]
    }
    _reply(mock_api, yesterday, last_slot)
    _reply(mock_api, today, {"code": 404}, status=404)
    soon = datetime(2026, 12, 11, 0, 31, tzinfo=UTC)
    await client.async_get_latest_readings("C03A", soon)
    readings = await client.async_get_latest_readings("C03A", soon)
    assert readings.time == datetime(2026, 12, 10, 23, 50, tzinfo=UTC)
    assert sum(1 for call in mock_api.mock_calls if str(call[1]) == yesterday) == 1
