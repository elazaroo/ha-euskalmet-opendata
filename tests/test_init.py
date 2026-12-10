"""Tests for setting up the Euskalmet (Open Data) integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState

from custom_components.euskalmet_opendata import create_client
from custom_components.euskalmet_opendata.api import (
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetConnectionError,
    EuskalmetInvalidKeyError,
)

from .conftest import make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant


async def test_create_client(hass: HomeAssistant, private_key_pem: str) -> None:
    """The client uses Home Assistant's HTTP session and the stored key."""
    assert isinstance(create_client(hass, private_key_pem), EuskalmetClient)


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
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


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
