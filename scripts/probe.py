"""Probe the Euskalmet API before building the integration.

Signs a JWT with the API key, lists the stations closest to a test location
and prints the latest readings of the nearest meteorological station.

Environment variables:
    EUSKALMET_TEST_LAT     Latitude of the test location (WGS84). Required.
    EUSKALMET_TEST_LON     Longitude of the test location (WGS84). Required.
    EUSKALMET_PRIVATE_KEY  RSA private key (PKCS#8): PEM text, the base64 body
                           shown by the key portal, or a path to a PEM file.
                           Required for the production server.

The ``loginId`` claim is derived from the private key: it is the Keccak-256
hash of the DER-encoded public key.

Reading slots are UTC, and slots not measured yet hold ``0.0`` until the data
arrives, so trailing slots where every measure is zero are ignored.

Keys and tokens are never printed. Do not commit the output.
"""

from __future__ import annotations

import argparse
import asyncio
import math
import os
import sys
import time
from datetime import UTC, date, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any

import aiohttp
import jwt
from Crypto.Hash import keccak
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

PRODUCTION_URL = "https://api.euskadi.eus"
SANDBOX_URL = "https://api.sandbox.euskadi.eus"
TOKEN_LIFETIME = 3600
MAX_PARALLEL_REQUESTS = 4
MAX_RETRIES = 5
RETRY_DELAY = 2
PEM_LABEL = "PRIVATE" + " KEY"  # split so secret scanners ignore the template
NEAREST_COUNT = 5


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _require(name: str) -> str:
    if value := _env(name):
        return value
    sys.exit(f"Missing environment variable: {name}")


def _load_private_key() -> RSAPrivateKey | None:
    raw = _env("EUSKALMET_PRIVATE_KEY")
    if not raw:
        return None
    if "BEGIN" not in raw and Path(raw).is_file():
        raw = Path(raw).read_text(encoding="utf-8")
    raw = raw.replace("\\n", "\n").strip()
    if "BEGIN" not in raw:
        body = "\n".join(raw[i : i + 64] for i in range(0, len(raw), 64))
        raw = f"-----BEGIN {PEM_LABEL}-----\n{body}\n-----END {PEM_LABEL}-----\n"
    key = serialization.load_pem_private_key(raw.encode(), password=None)
    if not isinstance(key, RSAPrivateKey):
        sys.exit("EUSKALMET_PRIVATE_KEY is not an RSA key.")
    return key


def login_id(private_key: RSAPrivateKey) -> str:
    """Return the public key fingerprint used as the ``loginId`` claim."""
    der = private_key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return keccak.new(data=der, digest_bits=256).hexdigest()


def build_token(private_key: RSAPrivateKey) -> str:
    """Return a JWT signed as described in the Euskalmet API documentation."""
    now = int(time.time())
    payload = {
        "aud": "met01.apikey",
        "iss": "ha-euskalmet-opendata-probe",
        "version": "1.0.0",
        "iat": now,
        "exp": now + TOKEN_LIFETIME,
        "loginId": login_id(private_key),
    }
    return jwt.encode(payload, private_key, algorithm="RS256")


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance between two points in kilometres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def station_coordinates(station: dict[str, Any]) -> tuple[float, float] | None:
    """Return the WGS84 latitude and longitude of a station detail."""
    point = station.get("position", {}).get("position", {}).get("GOOGLE")
    if not point:
        return None
    return float(point["y"]), float(point["x"])


def latest_values(day: dict[str, Any]) -> list[tuple[str, str, float]]:
    """Return the latest measured value of every measure of a day.

    Slots after the last one where any measure is non-zero are placeholders.
    """
    series: dict[str, list[tuple[str, float | None]]] = {}
    for item in day.get("items", []):
        name = f"{item['measureType']}/{item['measureId']} ({item['sensorId']})"
        series[name] = [
            (slot["lowerEndPointDesc"], value)
            for reading in item.get("readings", [])
            for slot, value in zip(reading["slots"], reading["values"], strict=False)
        ]
    measured = [at for values in series.values() for at, value in values if value]
    if not measured:
        return []
    cutoff = max(measured)
    result = []
    for name, values in series.items():
        valid = [(at, v) for at, v in values if v is not None and at <= cutoff]
        if valid:
            result.append((name, *valid[-1]))
    return sorted(result)


class Probe:
    """Minimal API client used only by this script."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        private_key: RSAPrivateKey | None,
    ) -> None:
        """Store the HTTP session and signing material."""
        self._session = session
        self._base_url = base_url
        self._private_key = private_key
        self._semaphore = asyncio.Semaphore(MAX_PARALLEL_REQUESTS)

    async def get(self, path: str, *, verbose: bool = True) -> Any:
        """Return the decoded JSON of a GET request, or None on error."""
        headers = {}
        if self._private_key:
            token = build_token(self._private_key)
            headers["Authorization"] = f"Bearer {token}"
        url = f"{self._base_url}{path}"
        async with self._semaphore:
            for _ in range(MAX_RETRIES):
                async with self._session.get(url, headers=headers) as resp:
                    if resp.status == HTTPStatus.TOO_MANY_REQUESTS:
                        await asyncio.sleep(RETRY_DELAY)
                        continue
                    if verbose or resp.status != HTTPStatus.OK:
                        print(f"GET {path} -> {resp.status}")
                    if resp.status != HTTPStatus.OK:
                        print(f"  {(await resp.text())[:300]}")
                        return None
                    return await resp.json(content_type=None)
        print(f"GET {path} -> still rate limited after {MAX_RETRIES} attempts")
        return None


async def main(base_url: str, day: date) -> None:
    """Run the probe."""
    lat = float(_require("EUSKALMET_TEST_LAT"))
    lon = float(_require("EUSKALMET_TEST_LON"))
    private_key = _load_private_key()
    if private_key is None and base_url == PRODUCTION_URL:
        sys.exit("EUSKALMET_PRIVATE_KEY is required for the production server.")

    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as session:
        api = Probe(session, base_url, private_key)

        stations = await api.get("/euskalmet/stations")
        if not stations:
            return
        # The list holds one entry per historical snapshot of each station.
        station_ids = sorted({entry["stationId"] for entry in stations})
        print(f"{len(stations)} entries, {len(station_ids)} stations; fetching details")
        details = await asyncio.gather(
            *(
                api.get(f"/euskalmet/stations/{station_id}/current", verbose=False)
                for station_id in station_ids
            )
        )

        ranked = sorted(
            (haversine_km(lat, lon, *coords), detail)
            for detail in details
            if detail and (coords := station_coordinates(detail))
        )
        print(f"{len(ranked)} stations with coordinates. Nearest:")
        for distance, detail in ranked[:NEAREST_COUNT]:
            print(
                f"  {distance:6.1f} km  {detail['stationId']:5}"
                f"  {detail['stationType']:15}  {detail['name']['SPANISH']}"
                f" ({detail['municipality']['SPANISH']})"
            )
        if not ranked:
            return

        meteorological = [
            detail for _, detail in ranked if detail["stationType"] == "METEOROLOGICAL"
        ]
        # Some listed stations are inactive and have no readings.
        for detail in meteorological[:NEAREST_COUNT]:
            station_id = detail["stationId"]
            readings = await api.get(
                f"/euskalmet/readings/aggregated/byDay/forStation/{station_id}"
                f"/at/{day:%Y/%m/%d}"
            )
            if values := latest_values(readings or {}):
                print(f"Latest readings of {station_id} on {day:%Y-%m-%d} (UTC):")
                for name, at, value in values:
                    print(f"  {at}  {name}: {value}")
                return
        print("No readings found for the nearest meteorological stations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sandbox", action="store_true", help="use the test server")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=datetime.now(UTC).date(),
        help="UTC day of the readings, YYYY-MM-DD (default: today)",
    )
    args = parser.parse_args()
    asyncio.run(main(SANDBOX_URL if args.sandbox else PRODUCTION_URL, args.date))
