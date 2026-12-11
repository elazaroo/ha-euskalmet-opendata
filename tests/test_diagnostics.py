"""Tests for the diagnostics of the Euskalmet (Open Data) integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.diagnostics import REDACTED
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)

from custom_components.euskalmet_opendata.api import EuskalmetConnectionError

from .conftest import ENTRY_OPTIONS, KEY, make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.typing import ClientSessionGenerator


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_client: object,  # noqa: ARG001
) -> None:
    """Diagnostics include the station and readings but never the key."""
    assert await async_setup_component(hass, "diagnostics", {})
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert KEY not in str(result)
    assert result["entry"] == {
        "state": "loaded",
        "data": {"private_key": REDACTED, "station_id": "C03A"},
        "options": ENTRY_OPTIONS,
    }
    assert result["station"]["station_id"] == "C03A"
    coordinator = result["station_coordinator"]
    assert coordinator["last_update_success"] is True
    assert coordinator["update_interval"] == "0:10:00"
    assert list(coordinator["readings"]) == ["measuresForAir/temperature"]
    assert result["forecast_coordinator"] == {
        "last_update_success": True,
        "location": {
            "zone_id": "great_bilbao",
            "location_id": "bilbao",
            "name": "Bilbao",
        },
        "daily": 4,
        "hourly": 4,
    }
    assert result["alert_coordinator"] == {
        "last_update_success": True,
        "zone_id": "BIZKAIA_COAST",
        "alerts": [],
    }
    assert result["coast_coordinator"] == {
        "started": True,
        "last_update_success": True,
        "tide_location": "bilbao",
        "data": {"sea": None, "tides": []},
    }
    assert result["pollen_coordinator"] == {
        "started": False,
        "last_update_success": True,
        "municipality_id": "020",
        "data": None,
    }


async def test_diagnostics_not_loaded(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_client: MagicMock,
) -> None:
    """An entry waiting to be set up still gives its configuration."""
    assert await async_setup_component(hass, "diagnostics", {})
    mock_client.async_get_station.side_effect = EuskalmetConnectionError("down")
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert result == {
        "entry": {
            "state": "setup_retry",
            "data": {"private_key": REDACTED, "station_id": "C03A"},
            "options": ENTRY_OPTIONS,
        }
    }
