"""Tests for the sea forecast and tide sensors."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.const import STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.euskalmet_opendata import nearest_tide_location
from custom_components.euskalmet_opendata.api import SeaForecast, Station, Tide
from custom_components.euskalmet_opendata.const import (
    COAST_UPDATE_INTERVAL,
    CONF_ZONE_ID,
    DOMAIN,
)

from .conftest import NOW, STATIONS, make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

SEA = SeaForecast(1.5, 15.0, "Marejadilla.", "Itsaskirria.", "Entre 4 y 10 km", None)
TIDES = [
    Tide(NOW - timedelta(hours=1), high=True, height=4.2),
    Tide(NOW + timedelta(minutes=30), high=False, height=1.3),
    Tide(NOW + timedelta(hours=8), high=True, height=3.9),
    Tide(NOW + timedelta(hours=14), high=False, height=1.4),
]


def _entity_id(hass: HomeAssistant, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"C03A_{key}")
    assert entity_id is not None
    return entity_id


async def _setup(hass: HomeAssistant, **options: str) -> None:
    entry = make_entry(**options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_coast_sensors(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A coastal station shows the sea forecast and the next tides of its port."""
    freezer.move_to(NOW)
    mock_client.async_get_sea_forecast.return_value = SEA
    mock_client.async_get_tides.return_value = TIDES
    await _setup(hass)
    mock_client.async_get_sea_forecast.assert_awaited_once()
    mock_client.async_get_tides.assert_awaited_once_with("bilbao")

    waves = hass.states.get("sensor.zorrotza_wave_height")
    assert waves.state == "1.5"
    assert waves.attributes["unit_of_measurement"] == "m"
    assert waves.attributes["forecast"] == "Marejadilla."
    assert waves.attributes["visibility"] == "Entre 4 y 10 km"
    assert hass.states.get("sensor.zorrotza_sea_temperature").state == "15.0"
    high = hass.states.get("sensor.zorrotza_next_high_tide")
    assert high.state == TIDES[2].time.isoformat()
    assert high.attributes["height"] == 3.9
    assert high.attributes["port"] == "Bilbao"
    low = hass.states.get("sensor.zorrotza_next_low_tide")
    assert low.state == TIDES[1].time.isoformat()

    # Once the low tide has passed, the next one is shown without new requests.
    freezer.move_to(TIDES[1].time + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    low = hass.states.get("sensor.zorrotza_next_low_tide")
    assert low.state == TIDES[3].time.isoformat()
    assert low.attributes["height"] == 1.4
    mock_client.async_get_tides.assert_awaited_once()

    # The next update reschedules the wait for the next tide.
    freezer.move_to(NOW + COAST_UPDATE_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_client.async_get_tides.await_count == 2
    freezer.move_to(TIDES[2].time + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.zorrotza_next_high_tide").state == STATE_UNKNOWN


async def test_coast_texts_in_basque(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Texts are in Basque when available and in Spanish otherwise."""
    hass.config.language = "eu"
    mock_client.async_get_sea_forecast.return_value = SEA
    await _setup(hass)
    waves = hass.states.get(_entity_id(hass, "wave_height"))
    assert waves.attributes["forecast"] == "Itsaskirria."
    assert waves.attributes["visibility"] == "Entre 4 y 10 km"


@pytest.mark.usefixtures("mock_client")
async def test_coast_without_data(hass: HomeAssistant) -> None:
    """Without a forecast or tides the sensors are unknown."""
    await _setup(hass)
    for key in ("wave_height", "water_temperature", "next_high_tide"):
        assert hass.states.get(_entity_id(hass, key)).state == STATE_UNKNOWN
    waves = hass.states.get(_entity_id(hass, "wave_height"))
    assert waves.attributes["forecast"] is None
    low = hass.states.get(_entity_id(hass, "next_low_tide"))
    assert low.attributes["height"] is None


async def test_inland_station(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """Inland the coast sensors are disabled and nothing is downloaded."""
    await _setup(hass, **{CONF_ZONE_ID: "interior_basins"})
    entity = er.async_get(hass).async_get(_entity_id(hass, "wave_height"))
    assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    mock_client.async_get_sea_forecast.assert_not_called()
    mock_client.async_get_tides.assert_not_called()


@pytest.mark.parametrize(
    ("longitude", "expected"),
    [(-2.968, "bilbao"), (-2.0, "pasaia"), (None, "bilbao")],
)
def test_nearest_tide_location(longitude: float | None, expected: str) -> None:
    """The tides of the closest port are used."""
    station = STATIONS[0]
    station = Station(
        station.station_id,
        station.name,
        station.station_type,
        station.municipality,
        station.province,
        station.latitude,
        longitude,
        station.altitude,
    )
    assert nearest_tide_location(station) == expected
