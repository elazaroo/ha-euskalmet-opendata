"""Tests for the Euskalmet (Open Data) config and options flows."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.euskalmet_opendata.api import (
    EuskalmetAuthenticationError,
    EuskalmetConnectionError,
    EuskalmetInvalidKeyError,
    Location,
    Station,
    StationReadings,
)
from custom_components.euskalmet_opendata.config_flow import (
    _location_selector,
    station_label,
    suggest_alert_zone,
    suggest_location,
)
from custom_components.euskalmet_opendata.const import (
    CONF_ALERT_ZONE,
    CONF_LOCATION,
    CONF_LOCATION_ID,
    CONF_PRIVATE_KEY,
    CONF_SCAN_INTERVAL,
    CONF_STATION_ID,
    CONF_ZONE_ID,
    DOMAIN,
)

from .conftest import (
    ENTRY_OPTIONS,
    KEY,
    LOCATIONS,
    NEW_KEY,
    make_entry,
    make_readings,
)

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry


def _station_options(result: dict) -> list[dict[str, str]]:
    selector = result["data_schema"].schema[CONF_STATION_ID]
    return selector.config["options"]


async def test_full_flow(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """A user enters a key, picks a station and a forecast location."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "url" in result["description_placeholders"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: f"  {KEY}\n"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"
    mock_client.create.assert_called_once_with(hass, KEY)
    assert _station_options(result) == [
        {"value": "C0X2", "label": "Bilbao · 0 km"},
        {"value": "C039", "label": "Deusto (Bilbao) · 3 km"},
        {"value": "C03A", "label": "Zorrotza (Bilbao) · 4 km"},
    ]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STATION_ID: "C03A"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "location"
    assert result["description_placeholders"] == {"station": "Zorrotza"}
    suggested = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
    }
    assert suggested == {
        CONF_LOCATION: "great_bilbao/bilbao",
        CONF_ALERT_ZONE: "bizkaia_coast",
    }

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_LOCATION: "great_bilbao/barakaldo", CONF_ALERT_ZONE: "bizkaia_interior"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Zorrotza"
    assert result["data"] == {CONF_PRIVATE_KEY: KEY, CONF_STATION_ID: "C03A"}
    assert result["options"] == {
        CONF_ZONE_ID: "great_bilbao",
        CONF_LOCATION_ID: "barakaldo",
        CONF_ALERT_ZONE: "BIZKAIA_INTERIOR",
        CONF_SCAN_INTERVAL: 10,
    }
    assert result["result"].unique_id == "C03A"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (EuskalmetInvalidKeyError("bad"), "invalid_key"),
        (EuskalmetAuthenticationError("denied"), "invalid_auth"),
        (EuskalmetConnectionError("down"), "cannot_connect"),
        (RuntimeError("boom"), "unknown"),
    ],
)
async def test_user_errors(
    hass: HomeAssistant, mock_client: MagicMock, error: Exception, expected: str
) -> None:
    """Key validation errors are shown and the user can try again."""
    mock_client.async_validate.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: KEY}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    mock_client.async_validate.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: KEY}
    )
    assert result["step_id"] == "station"


async def test_unparsable_key(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """A key that cannot be parsed is reported before any request."""
    mock_client.create.side_effect = EuskalmetInvalidKeyError("bad")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: "not a key"}
    )
    assert result["errors"] == {"base": "invalid_key"}


async def test_reuse_configured_key(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """A second station reuses the stored key and hides configured stations."""
    make_entry().add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "station"
    mock_client.create.assert_called_once_with(hass, KEY)
    assert [option["value"] for option in _station_options(result)] == [
        "C0X2",
        "C039",
    ]


async def test_station_list_is_cached(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Listing all stations is expensive, so a second flow uses the cache."""
    for _ in range(2):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PRIVATE_KEY: KEY}
        )
        assert result["step_id"] == "station"
        hass.config_entries.flow.async_abort(result["flow_id"])
    mock_client.async_get_stations.assert_called_once()


@pytest.mark.usefixtures("mock_client")
async def test_no_stations(hass: HomeAssistant) -> None:
    """The flow aborts when every station is configured or unusable."""
    for station_id in ("C03A", "C039", "C0X2"):
        make_entry(station_id).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_stations"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (EuskalmetConnectionError("down"), "cannot_connect"),
        (EuskalmetAuthenticationError("denied"), "invalid_auth"),
    ],
)
async def test_station_list_error(
    hass: HomeAssistant, mock_client: MagicMock, error: Exception, reason: str
) -> None:
    """The flow aborts when the station list cannot be fetched."""
    mock_client.async_get_stations.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: KEY}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason


async def _station_step(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: KEY}
    )
    return result["flow_id"]


@pytest.mark.parametrize(
    ("readings", "error"),
    [
        (StationReadings("C03A", {}), "no_recent_readings"),
        (make_readings(timedelta(days=2)), "no_recent_readings"),
        (EuskalmetConnectionError("down"), "cannot_connect"),
    ],
)
async def test_station_without_recent_readings(
    hass: HomeAssistant,
    mock_client: MagicMock,
    readings: StationReadings | Exception,
    error: str,
) -> None:
    """A station that is not reporting cannot be chosen."""
    flow_id = await _station_step(hass)
    if isinstance(readings, Exception):
        mock_client.async_get_latest_readings.side_effect = readings
    else:
        mock_client.async_get_latest_readings.return_value = readings
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_STATION_ID: "C039"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "station"
    assert result["errors"] == {"base": error}


def _default_station(result: dict) -> str:
    for key in result["data_schema"].schema:
        if key == CONF_STATION_ID:
            return key.default()
    raise AssertionError


@pytest.mark.parametrize(
    ("silent", "default"),
    [
        ((), "C0X2"),
        (("C0X2",), "C039"),
        (("C0X2", "C039", "C03A"), "C0X2"),
    ],
)
async def test_default_station_is_reporting(
    hass: HomeAssistant,
    mock_client: MagicMock,
    silent: tuple[str, ...],
    default: str,
) -> None:
    """The nearest station that is reporting is preselected."""
    reporting = make_readings(timedelta(minutes=15))

    async def readings(station_id: str) -> StationReadings:
        if station_id in silent:
            return StationReadings(station_id, {})
        return reporting

    mock_client.async_get_latest_readings.side_effect = readings
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: KEY}
    )
    assert _default_station(result) == default


async def test_default_station_check_fails(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """When the check fails the nearest station is preselected."""
    mock_client.async_get_latest_readings.side_effect = EuskalmetConnectionError("down")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: KEY}
    )
    assert result["step_id"] == "station"
    assert _default_station(result) == "C0X2"
    mock_client.async_get_latest_readings.assert_called_once()


@pytest.mark.usefixtures("mock_client")
async def test_station_configured_meanwhile(hass: HomeAssistant) -> None:
    """A station added by another flow in the meantime aborts this one."""
    flow_id = await _station_step(hass)
    make_entry("C039").add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_STATION_ID: "C039"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_location_list_error(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """The flow aborts when the forecast locations cannot be fetched."""
    flow_id = await _station_step(hass)
    mock_client.async_get_all_locations.side_effect = EuskalmetConnectionError("x")
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_STATION_ID: "C039"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_reauth(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """A new key replaces the old one in every entry that shared it."""
    entry = make_entry("C03A")
    sibling = make_entry("C039")
    other = make_entry("C0X2", key="another-key")
    for item in (entry, sibling, other):
        item.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"]["station"] == "C03A"

    mock_client.async_validate.side_effect = EuskalmetAuthenticationError("denied")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: "rejected"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_client.async_validate.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PRIVATE_KEY: NEW_KEY}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_PRIVATE_KEY] == NEW_KEY
    assert sibling.data[CONF_PRIVATE_KEY] == NEW_KEY
    assert other.data[CONF_PRIVATE_KEY] == "another-key"


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.usefixtures("mock_client")
async def test_options_flow(hass: HomeAssistant) -> None:
    """The interval, forecast location and warning zone can be changed."""
    entry = await _setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    suggested = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
    }
    assert suggested == {
        CONF_SCAN_INTERVAL: 10,
        CONF_LOCATION: "great_bilbao/bilbao",
        CONF_ALERT_ZONE: "bizkaia_coast",
    }

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SCAN_INTERVAL: 15,
            CONF_LOCATION: "great_bilbao/barakaldo",
            CONF_ALERT_ZONE: "bizkaia_interior",
        },
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        CONF_ZONE_ID: "great_bilbao",
        CONF_LOCATION_ID: "barakaldo",
        CONF_ALERT_ZONE: "BIZKAIA_INTERIOR",
        CONF_SCAN_INTERVAL: 15,
    }


@pytest.mark.usefixtures("mock_client")
async def test_options_flow_drops_unused_keys(hass: HomeAssistant) -> None:
    """Options no longer used, like the old location name, are dropped."""
    entry = make_entry(location_name="Bilbao")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SCAN_INTERVAL: 5,
            CONF_LOCATION: "great_bilbao/bilbao",
            CONF_ALERT_ZONE: "bizkaia_coast",
        },
    )
    await hass.async_block_till_done()
    assert entry.options == {**ENTRY_OPTIONS, CONF_SCAN_INTERVAL: 5}


async def test_options_flow_not_loaded(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Options can be changed while the entry waits to be set up."""
    mock_client.async_get_station.side_effect = EuskalmetConnectionError("down")
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_SCAN_INTERVAL: 15,
            CONF_LOCATION: "great_bilbao/bilbao",
            CONF_ALERT_ZONE: "bizkaia_coast",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SCAN_INTERVAL] == 15


async def test_options_flow_cannot_connect(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """The options flow aborts when the locations cannot be fetched."""
    entry = await _setup(hass)
    mock_client.async_get_all_locations.side_effect = EuskalmetConnectionError("x")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


@pytest.mark.parametrize(
    ("name", "municipality", "distance", "expected"),
    [
        ("Deusto", "Bilbao", 3.6, "Deusto (Bilbao) · 4 km"),
        ("Bilbao", "Bilbao", 0.04, "Bilbao · 0 km"),
        ("Almike (Bermeo)", "Bermeo", 7.9, "Almike (Bermeo) · 8 km"),
        (
            "Arrasate",
            "Arrasate/Mondragón",
            12.4,
            "Arrasate (Arrasate/Mondragón) · 12 km",
        ),
        ("Unknown", None, 1.2, "Unknown · 1 km"),
    ],
)
def test_station_label(
    name: str, municipality: str | None, distance: float, expected: str
) -> None:
    """The municipality is added once, and the distance in whole km."""
    station = Station(
        "C000", name, "METEOROLOGICAL", municipality, None, None, None, None
    )
    assert station_label(station, distance) == expected


@pytest.mark.parametrize(
    ("municipality", "expected"),
    [
        ("Bilbao", "great_bilbao/bilbao"),
        ("Vitoria-Gasteiz", "interior_basins/gasteiz"),
        ("Laguardia", "ebro_valley/laguardia"),
        ("Atlantis", None),
        (None, None),
    ],
)
def test_suggest_location(municipality: str | None, expected: str | None) -> None:
    """The station's municipality selects a matching forecast location."""
    assert suggest_location(municipality, LOCATIONS) == expected


@pytest.mark.parametrize(
    ("province", "zone", "expected"),
    [
        ("Bizkaia", "great_bilbao", "BIZKAIA_COAST"),
        ("Bizkaia", "cantabrian_valleys", "BIZKAIA_INTERIOR"),
        ("Gipuzkoa", "donostialdea", "GIPUZKOA_COAST"),
        ("Gipuzkoa", None, "GIPUZKOA_INTERIOR"),
        ("Álava", "ebro_valley", "CORE"),
        ("Araba/Álava", "interior_basins", "TRANSITION"),
        ("Navarra", None, None),
        (None, None, None),
    ],
)
def test_suggest_alert_zone(
    province: str | None, zone: str | None, expected: str | None
) -> None:
    """The province and forecast zone suggest a warning zone."""
    assert suggest_alert_zone(province, zone) == expected


async def test_reconfigure(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """Moving to another station keeps the entity ids and the device."""
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    (device,) = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    assert device.identifiers == {(DOMAIN, "C03A")}
    entity_ids = {
        entity.entity_id
        for entity in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    }
    assert "weather.zorrotza" in entity_ids

    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "station"
    mock_client.create.assert_called_once_with(hass, KEY)
    assert "C03A" not in {option["value"] for option in _station_options(result)}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_STATION_ID: "C039"}
    )
    assert result["step_id"] == "location"
    assert result["description_placeholders"] == {"station": "Deusto"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_LOCATION: "great_bilbao/barakaldo", CONF_ALERT_ZONE: "bizkaia_interior"},
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.unique_id == "C039"
    assert entry.title == "Deusto"
    assert entry.data == {CONF_PRIVATE_KEY: KEY, CONF_STATION_ID: "C039"}
    assert entry.options == {
        **ENTRY_OPTIONS,
        CONF_LOCATION_ID: "barakaldo",
        CONF_ALERT_ZONE: "BIZKAIA_INTERIOR",
    }
    entities = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert {entity.entity_id for entity in entities} == entity_ids
    assert all(entity.unique_id.startswith("C039_") for entity in entities)
    moved = device_registry.async_get(device.id)
    assert moved.identifiers == {(DOMAIN, "C039")}
    assert moved.name == "Deusto"
    assert entry.runtime_data.station.station_id == "C039"


@pytest.mark.parametrize(
    ("keep", "expected"),
    [
        (None, "cantabrian_mountains/asparrena"),
        ("cantabrian_valleys/asparrena", "cantabrian_valleys/asparrena"),
    ],
)
def test_location_selector_without_repeated_names(
    keep: str | None, expected: str
) -> None:
    """A town listed in two zones is offered once, keeping the chosen one."""
    locations = [
        Location("cantabrian_mountains", "asparrena"),
        Location("cantabrian_valleys", "abadino"),
        Location("cantabrian_valleys", "asparrena"),
    ]
    options = _location_selector(locations, keep).config["options"]
    assert [(option["label"], option["value"]) for option in options] == [
        ("Abadiño", "cantabrian_valleys/abadino"),
        ("Asparrena", expected),
    ]
