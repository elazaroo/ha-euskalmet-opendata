"""Tests for setting up the Euskalmet (Open Data) integration."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.euskalmet_opendata.api import (
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetConnectionError,
    EuskalmetInvalidKeyError,
)
from custom_components.euskalmet_opendata.const import (
    CONF_PRIVATE_KEY,
    CONF_STATION_ID,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return a config entry for one station."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="C03A",
        data={CONF_PRIVATE_KEY: "test-private-key", CONF_STATION_ID: "C03A"},
    )
    entry.add_to_hass(hass)
    return entry


async def test_setup_and_unload(hass: HomeAssistant, private_key_pem: str) -> None:
    """An entry with a valid key is set up with a real client and unloaded."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="C039",
        data={CONF_PRIVATE_KEY: private_key_pem, CONF_STATION_ID: "C039"},
    )
    entry.add_to_hass(hass)
    with patch.object(EuskalmetClient, "async_validate") as validate:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    validate.assert_awaited_once()
    assert entry.state is ConfigEntryState.LOADED
    assert isinstance(entry.runtime_data.client, EuskalmetClient)

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    "error",
    [EuskalmetAuthenticationError("denied"), EuskalmetInvalidKeyError("bad")],
)
async def test_setup_auth_failed(
    hass: HomeAssistant, entry: MockConfigEntry, error: Exception
) -> None:
    """A rejected key starts a reauthentication flow."""
    client = MagicMock(spec=EuskalmetClient)
    client.async_validate.side_effect = error
    with patch(
        "custom_components.euskalmet_opendata.create_client", return_value=client
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_setup_not_ready(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """A connection error makes Home Assistant retry later."""
    client = MagicMock(spec=EuskalmetClient)
    client.async_validate.side_effect = EuskalmetConnectionError("down")
    with patch(
        "custom_components.euskalmet_opendata.create_client", return_value=client
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
