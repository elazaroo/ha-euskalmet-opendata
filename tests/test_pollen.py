"""Tests for the pollen sensor."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

import pytest
from homeassistant.const import STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er

from custom_components.euskalmet_opendata import nearest_pollen_station
from custom_components.euskalmet_opendata.api import PollenCount
from custom_components.euskalmet_opendata.const import DOMAIN, POLLEN_ATTRIBUTION

from .conftest import STATIONS, make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant

COUNT = PollenCount(
    date(2026, 11, 28), 14.0, {"Cupress/Taxaceae": 10.0, "Urticaceae": 4.0}
)


async def _setup(hass: HomeAssistant, *, enabled: bool) -> str | None:
    entity_registry = er.async_get(hass)
    entry = make_entry()
    entry.add_to_hass(hass)
    if enabled:
        entity_registry.async_get_or_create(
            "sensor",
            DOMAIN,
            "C03A_pollen",
            config_entry=entry,
            suggested_object_id="zorrotza_pollen",
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entity_registry.async_get_entity_id("sensor", DOMAIN, "C03A_pollen")


async def test_pollen_disabled_by_default(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """The sensor is disabled by default and downloads nothing."""
    entity_id = await _setup(hass, enabled=False)
    entity = er.async_get(hass).async_get(entity_id)
    assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    mock_client.async_get_pollen.assert_not_called()


async def test_pollen_sensor(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """Once enabled, the latest count of the nearest trap is shown."""
    mock_client.async_get_pollen.return_value = COUNT
    entity_id = await _setup(hass, enabled=True)
    mock_client.async_get_pollen.assert_awaited_once_with("020")
    state = hass.states.get(entity_id)
    assert state.state == "14.0"
    assert state.attributes["unit_of_measurement"] == "grains/m³"
    assert state.attributes["date"] == "2026-11-28"
    assert state.attributes["station"] == "Bilbao"
    assert state.attributes["species"] == COUNT.species
    assert state.attributes["attribution"] == POLLEN_ATTRIBUTION


@pytest.mark.usefixtures("mock_client")
async def test_pollen_without_counts(hass: HomeAssistant) -> None:
    """Without counts the sensor is unknown."""
    state = hass.states.get(await _setup(hass, enabled=True))
    assert state.state == STATE_UNKNOWN
    assert state.attributes["date"] is None
    assert state.attributes["species"] == {}


def test_nearest_pollen_station() -> None:
    """Each station uses the closest of the three pollen traps."""
    assert nearest_pollen_station(STATIONS[0]) == "020"
    assert nearest_pollen_station(STATIONS[3]) == "020"
