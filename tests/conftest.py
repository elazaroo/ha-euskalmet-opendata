"""Shared fixtures for the Euskalmet (Open Data) tests."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.euskalmet_opendata.api import (
    DailyForecast,
    EuskalmetClient,
    HourlyForecast,
    Location,
    Measurement,
    Station,
    StationReadings,
)
from custom_components.euskalmet_opendata.const import (
    CONF_ALERT_ZONE,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_PRIVATE_KEY,
    CONF_SCAN_INTERVAL,
    CONF_STATION_ID,
    CONF_ZONE_ID,
    DOMAIN,
)

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant

FIXTURES = Path(__file__).parent / "fixtures"


@cache
def load_fixture(name: str) -> Any:
    """Return a JSON fixture recorded from the API and anonymized."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@cache
def _private_key_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def private_key_pem() -> str:
    """Return a throwaway RSA private key in PEM format."""
    return _private_key_pem()


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components in every test."""


KEY = "test-private-key"
NEW_KEY = "new-private-key"

STATIONS = [
    Station(
        "C03A", "Zorrotza", "METEOROLOGICAL", "Bilbao", "Bizkaia", 43.285, -2.968, 3
    ),
    Station("C039", "Deusto", "METEOROLOGICAL", "Bilbao", "Bizkaia", 43.283, -2.968, 3),
    Station("C0B0", "La Merced", "GAUGING", "Bilbao", "Bizkaia", 43.260, -2.927, 7),
    Station("C0X1", "Unknown", "METEOROLOGICAL", None, None, None, None, None),
    Station(
        "C0X2", "Bilbao", "METEOROLOGICAL", "Bilbao", "Bizkaia", 43.263, -2.935, 20
    ),
]
LOCATIONS = [
    Location(entry["regionZoneId"], entry["regionZoneLocationId"])
    for entry in load_fixture("locations_great_bilbao.json")
] + [Location("ebro_valley", "laguardia"), Location("interior_basins", "gasteiz")]

ENTRY_OPTIONS = {
    CONF_ZONE_ID: "great_bilbao",
    CONF_LOCATION_ID: "bilbao",
    CONF_LOCATION_NAME: "Bilbao",
    CONF_ALERT_ZONE: "BIZKAIA_COAST",
    CONF_SCAN_INTERVAL: 10,
}


NOW = datetime(2026, 12, 10, 6, 33, tzinfo=UTC)
DAILY = [
    DailyForecast(date(2026, 12, 9), "03", "Nuboso", 5.0, 9.0),
    DailyForecast(date(2026, 12, 10), "04", "Muy nuboso", 6.8, 10.9),
    DailyForecast(date(2026, 12, 11), "12", "Lluvia débil", 7.1, 12.3),
    DailyForecast(date(2026, 12, 12), "33", "Tormenta con lluvia", None, None),
]
HOURLY = [
    HourlyForecast(NOW.replace(hour=5, minute=0), "04", "Muy nuboso", 8, 0, 3, 135),
    HourlyForecast(NOW.replace(hour=6, minute=0), "00", "Despejado", 8.1, 0, 3.4, 140),
    HourlyForecast(
        NOW.replace(hour=7, minute=0), "12", "Lluvia débil", 8.5, 0.4, 4, 150
    ),
    HourlyForecast(NOW.replace(hour=12, minute=0), "00", "Despejado", 11, 0, 5, 200),
]


def make_readings(age: timedelta) -> StationReadings:
    """Return readings of one measure taken some time ago."""
    time = dt_util.utcnow() - age
    measurement = Measurement("measuresForAir", "temperature", "R0BB", 8.4, time)
    return StationReadings("C03A", {measurement.key: measurement})


@pytest.fixture(autouse=True)
def home(hass: HomeAssistant) -> None:
    """Place Home Assistant in central Bilbao."""
    hass.config.latitude = 43.2630
    hass.config.longitude = -2.9350


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """Return a mocked API client used by the flows and the integration."""
    client = MagicMock(spec=EuskalmetClient)
    client.async_get_stations.return_value = STATIONS
    client.async_get_station.side_effect = lambda station_id: next(
        station for station in STATIONS if station.station_id == station_id
    )
    client.async_get_latest_readings.return_value = make_readings(timedelta(minutes=15))
    client.async_get_all_locations.return_value = LOCATIONS
    client.async_get_daily_forecast.return_value = DAILY
    client.async_get_hourly_forecast.return_value = HOURLY
    client.async_get_alerts.return_value = []
    client.async_get_radar_frame.return_value = None
    client.async_get_sea_forecast.return_value = None
    client.async_get_tides.return_value = []
    client.async_get_pollen.return_value = None
    client.async_get_location.side_effect = lambda zone, loc: Location(
        zone, loc, loc.capitalize() + " (official)"
    )
    with (
        patch(
            "custom_components.euskalmet_opendata.config_flow.async_create_client",
            return_value=client,
        ) as create_flow_client,
        patch(
            "custom_components.euskalmet_opendata.async_create_client",
            return_value=client,
        ),
    ):
        client.create = create_flow_client
        yield client


def make_entry(
    station_id: str = "C03A", key: str = KEY, **options: Any
) -> MockConfigEntry:
    """Return a config entry for a station."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=station_id,
        unique_id=station_id,
        data={CONF_PRIVATE_KEY: key, CONF_STATION_ID: station_id},
        options=ENTRY_OPTIONS | options,
    )
