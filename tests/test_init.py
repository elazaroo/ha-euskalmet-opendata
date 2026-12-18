"""Tests for setting up the Euskalmet (Open Data) integration."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.euskalmet_opendata import async_create_client
from custom_components.euskalmet_opendata.api import (
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetConnectionError,
    EuskalmetInvalidKeyError,
    EuskalmetNotFoundError,
    StationReadings,
)
from custom_components.euskalmet_opendata.const import DOMAIN

from .conftest import make_entry, make_readings

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant


async def test_create_client(hass: HomeAssistant, private_key_pem: str) -> None:
    """The client uses Home Assistant's HTTP session and the stored key."""
    client = await async_create_client(hass, private_key_pem)
    assert isinstance(client, EuskalmetClient)


async def test_setup_and_unload(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """An entry is set up with its station and readings, then unloaded."""
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.station.name == "Zorrotza"
    mock_client.async_get_latest_readings.assert_awaited_once_with("C03A")

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.usefixtures("mock_client")
async def test_device_without_model(hass: HomeAssistant) -> None:
    """The station type is not shown, and is cleared from older devices."""
    entry = make_entry()
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "C03A")},
        model="Meteorological",
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device = registry.async_get_device_by_identifier((DOMAIN, "C03A"), entry.entry_id)
    assert device is not None
    assert device.model is None
    assert device.name == "Zorrotza"


@pytest.mark.parametrize(
    "error",
    [EuskalmetAuthenticationError("denied"), EuskalmetInvalidKeyError("bad")],
)
@pytest.mark.parametrize("method", ["async_get_station", "async_get_latest_readings"])
async def test_setup_auth_failed(
    hass: HomeAssistant, mock_client: MagicMock, method: str, error: Exception
) -> None:
    """A rejected key starts a reauthentication flow."""
    getattr(mock_client, method).side_effect = error
    mock_client.async_validate.side_effect = error
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


@pytest.mark.parametrize("check", [None, EuskalmetConnectionError("down")])
@pytest.mark.parametrize("method", ["async_get_station", "async_get_latest_readings"])
async def test_single_refusal_keeps_key(
    hass: HomeAssistant, mock_client: MagicMock, method: str, check: Exception | None
) -> None:
    """A refused request is retried unless the key itself is refused."""
    getattr(mock_client, method).side_effect = EuskalmetAuthenticationError("denied")
    mock_client.async_validate.side_effect = check
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress()
    mock_client.async_validate.assert_awaited_once()


async def test_station_withdrawn(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """A station that no longer exists raises the repair issue and is retried."""
    mock_client.async_get_station.side_effect = EuskalmetNotFoundError("gone")
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    issue = ir.async_get(hass).async_get_issue(
        DOMAIN, f"station_not_reporting_{entry.entry_id}"
    )
    assert issue.translation_placeholders == {"station": entry.title}


async def test_optional_data_does_not_block_setup(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """The station loads even when the forecast and warnings fail."""
    mock_client.async_get_daily_forecast.side_effect = EuskalmetConnectionError("down")
    mock_client.async_get_alerts.side_effect = EuskalmetConnectionError("down")
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.zorrotza_temperature").state != "unavailable"
    assert hass.states.get("weather.zorrotza").state == "unavailable"
    assert hass.states.get("binary_sensor.zorrotza_weather_warning").state == (
        "unavailable"
    )


@pytest.mark.parametrize("method", ["async_get_station", "async_get_latest_readings"])
async def test_setup_not_ready(
    hass: HomeAssistant, mock_client: MagicMock, method: str
) -> None:
    """A connection error makes Home Assistant retry later."""
    getattr(mock_client, method).side_effect = EuskalmetConnectionError("down")
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_station_not_reporting(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A silent station raises a repair issue until readings come back."""
    issue_registry = ir.async_get(hass)
    mock_client.async_get_latest_readings.return_value = make_readings(
        timedelta(hours=13)
    )
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"station_not_reporting_{entry.entry_id}"
    issue = issue_registry.async_get_issue(DOMAIN, issue_id)
    assert issue.translation_key == "station_not_reporting"
    assert issue.translation_placeholders == {"station": "Zorrotza"}

    mock_client.async_get_latest_readings.return_value = make_readings(
        timedelta(minutes=15)
    )
    freezer.tick(timedelta(minutes=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None


async def test_unload_withdraws_issue(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Unloading a station removes its repair issue."""
    mock_client.async_get_latest_readings.return_value = StationReadings("C03A", {})
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issue_registry = ir.async_get(hass)
    issue_id = f"station_not_reporting_{entry.entry_id}"
    assert issue_registry.async_get_issue(DOMAIN, issue_id)

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert issue_registry.async_get_issue(DOMAIN, issue_id) is None
