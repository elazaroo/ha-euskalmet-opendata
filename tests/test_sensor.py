"""Tests for the station sensors and their coordinator."""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.euskalmet_opendata.api import (
    EuskalmetAuthenticationError,
    EuskalmetConnectionError,
    EuskalmetRateLimitError,
    StationReadings,
)
from custom_components.euskalmet_opendata.const import ATTRIBUTION, STALE_AFTER

from .conftest import NOW, load_fixture, make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

READINGS = StationReadings.from_api(
    "C03A", date(2026, 12, 10), load_fixture("readings_C03A.json")
)
INTERVAL = timedelta(minutes=10)


@pytest.fixture
async def entry(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> MockConfigEntry:
    """Set up a station whose latest readings are the recorded fixture."""
    freezer.move_to(NOW)
    mock_client.async_get_latest_readings.return_value = READINGS
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("entry")
async def test_sensor_values(hass: HomeAssistant) -> None:
    """Every measure of the station gets a sensor with its latest value."""
    expected = {
        "sensor.zorrotza_temperature": ("8.39", "°C"),
        "sensor.zorrotza_humidity": ("100.0", "%"),
        "sensor.zorrotza_pressure": ("1030.0", "hPa"),
        "sensor.zorrotza_solar_irradiance": ("1.53", "W/m²"),
        "sensor.zorrotza_precipitation_10_min": ("0.0", "mm"),
        "sensor.zorrotza_wind_speed": ("12.132", "km/h"),
        "sensor.zorrotza_wind_gust": ("17.64", "km/h"),
        "sensor.zorrotza_wind_direction": ("135.0", "°"),
    }
    for entity_id, (value, unit) in expected.items():
        state = hass.states.get(entity_id)
        assert state is not None, entity_id
        assert state.state == value, entity_id
        assert state.attributes["unit_of_measurement"] == unit
        assert state.attributes[ATTR_ATTRIBUTION] == ATTRIBUTION

    last = hass.states.get("sensor.zorrotza_last_reading")
    assert last is not None
    assert last.state == READINGS.time.isoformat()


async def test_only_measured_sensors(
    entry: MockConfigEntry, entity_registry: er.EntityRegistry
) -> None:
    """Measures the station does not report get no sensor."""
    entries = [
        item
        for item in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
        if item.domain == "sensor"
    ]
    assert sorted(item.unique_id for item in entries) == [
        "C03A_humidity",
        "C03A_irradiance",
        "C03A_last_reading",
        "C03A_precipitation",
        "C03A_pressure",
        "C03A_temperature",
        "C03A_wind_direction",
        "C03A_wind_gust",
        "C03A_wind_speed",
    ]
    device = entries[0].device_id
    assert all(item.device_id == device for item in entries)


async def test_diagnostic_sensors_disabled(
    hass: HomeAssistant,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
    entity_registry: er.EntityRegistry,
) -> None:
    """The wind deviation sensors exist but are disabled by default."""
    freezer.move_to(NOW)
    sample = next(iter(READINGS.measurements.values()))
    extra = {
        f"measuresForWind/{name}": type(sample)(
            "measuresForWind", name, "R0BB", 1.0, sample.time
        )
        for name in ("speed_sigma", "direction_sigma")
    }
    mock_client.async_get_latest_readings.return_value = StationReadings(
        "C03A", READINGS.measurements | extra
    )
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    for key in ("wind_speed_deviation", "wind_direction_deviation"):
        entity_id = entity_registry.async_get_entity_id(
            "sensor", "euskalmet_opendata", f"C03A_{key}"
        )
        assert entity_id is not None
        registry_entry = entity_registry.async_get(entity_id)
        assert registry_entry is not None
        assert registry_entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


@pytest.mark.usefixtures("entry")
async def test_stale_readings_unavailable(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Old values are shown as unavailable instead of as current."""
    freezer.move_to(READINGS.time + STALE_AFTER)
    await _tick(hass, freezer)
    assert hass.states.get("sensor.zorrotza_temperature").state == STATE_UNAVAILABLE
    last = hass.states.get("sensor.zorrotza_last_reading")
    assert last.state == READINGS.time.isoformat()


@pytest.mark.usefixtures("entry")
async def test_missing_measure_unavailable(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A measure that stops being reported becomes unavailable."""
    measurements = dict(READINGS.measurements)
    del measurements["measuresForAir/temperature"]
    mock_client.async_get_latest_readings.return_value = StationReadings(
        "C03A", measurements
    )
    await _tick(hass, freezer)
    assert hass.states.get("sensor.zorrotza_temperature").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.zorrotza_humidity").state == "100.0"


async def test_update_failure_and_backoff(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Failed updates make sensors unavailable and back off exponentially."""
    coordinator = entry.runtime_data.station_coordinator
    mock_client.async_get_latest_readings.side_effect = EuskalmetConnectionError("x")
    delays = []
    for _ in range(5):
        await coordinator.async_refresh()
        delays.append(coordinator.last_exception.retry_after)
    assert delays == [600, 1200, 2400, 3600, 3600]
    await _tick(hass, freezer)
    assert hass.states.get("sensor.zorrotza_temperature").state == STATE_UNAVAILABLE

    mock_client.async_get_latest_readings.side_effect = EuskalmetRateLimitError(
        "slow down", 7200
    )
    await coordinator.async_refresh()
    assert coordinator.last_exception.retry_after == 7200

    mock_client.async_get_latest_readings.side_effect = None
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.zorrotza_temperature").state == "8.39"

    mock_client.async_get_latest_readings.side_effect = EuskalmetRateLimitError(
        "slow down", None
    )
    await coordinator.async_refresh()
    assert coordinator.last_exception.retry_after == 600


async def test_update_auth_failed(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A key rejected during an update starts a reauthentication flow."""
    mock_client.async_get_latest_readings.side_effect = EuskalmetAuthenticationError(
        "denied"
    )
    await _tick(hass, freezer)
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
    assert flows[0]["context"]["entry_id"] == entry.entry_id


@pytest.mark.parametrize(
    ("language", "entity_ids"),
    [
        (
            "es",
            [
                "sensor.zorrotza_temperatura",
                "sensor.zorrotza_presion",
                "sensor.zorrotza_velocidad_del_viento",
                "binary_sensor.zorrotza_aviso_meteorologico",
                "weather.zorrotza",
            ],
        ),
        (
            "eu",
            [
                "sensor.zorrotza_tenperatura",
                "sensor.zorrotza_presioa",
                "sensor.zorrotza_haizearen_abiadura",
                "binary_sensor.zorrotza_abisu_meteorologikoa",
                "weather.zorrotza",
            ],
        ),
    ],
)
async def test_entity_ids_follow_language(
    hass: HomeAssistant,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
    language: str,
    entity_ids: list[str],
) -> None:
    """Entity ids come from the translated names, as the README documents."""
    hass.config.language = language
    freezer.move_to(NOW)
    mock_client.async_get_latest_readings.return_value = READINGS
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    for entity_id in entity_ids:
        assert hass.states.get(entity_id) is not None, entity_id
