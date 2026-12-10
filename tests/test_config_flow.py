"""Tests for the Euskalmet (Open Data) config and options flows."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.euskalmet_opendata.api import (
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetConnectionError,
    EuskalmetInvalidKeyError,
    Location,
    Measurement,
    Station,
    StationReadings,
)
from custom_components.euskalmet_opendata.config_flow import (
    suggest_alert_zone,
    suggest_location,
)
from custom_components.euskalmet_opendata.const import (
    CONF_ALERT_ZONE,
    CONF_LOCATION,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_PRIVATE_KEY,
    CONF_SCAN_INTERVAL,
    CONF_STATION_ID,
    CONF_ZONE_ID,
    DOMAIN,
)

from .conftest import load_fixture

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant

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


def _readings(age: timedelta) -> StationReadings:
    time = dt_util.utcnow() - age
    measurement = Measurement("air", "temperature", "R0BB", 8.4, time)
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
    client.async_get_latest_readings.return_value = _readings(timedelta(minutes=15))
    client.async_get_all_locations.return_value = LOCATIONS
    client.async_get_location.side_effect = lambda zone, loc: Location(
        zone, loc, loc.capitalize() + " (official)"
    )
    with (
        patch(
            "custom_components.euskalmet_opendata.config_flow.create_client",
            return_value=client,
        ) as create_flow_client,
        patch(
            "custom_components.euskalmet_opendata.create_client", return_value=client
        ),
    ):
        client.create = create_flow_client
        yield client


def _entry(station_id: str = "C03A", key: str = KEY) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=station_id,
        unique_id=station_id,
        data={CONF_PRIVATE_KEY: key, CONF_STATION_ID: station_id},
        options=ENTRY_OPTIONS,
    )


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
        {"value": "C0X2", "label": "Bilbao · 0.0 km"},
        {"value": "C039", "label": "Deusto (Bilbao) · 3.5 km"},
        {"value": "C03A", "label": "Zorrotza (Bilbao) · 3.6 km"},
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
        CONF_LOCATION_NAME: "Barakaldo (official)",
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
    _entry().add_to_hass(hass)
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
        _entry(station_id).add_to_hass(hass)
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
        (_readings(timedelta(days=2)), "no_recent_readings"),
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


@pytest.mark.usefixtures("mock_client")
async def test_station_configured_meanwhile(hass: HomeAssistant) -> None:
    """A station added by another flow in the meantime aborts this one."""
    flow_id = await _station_step(hass)
    _entry("C039").add_to_hass(hass)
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


async def test_location_name_unavailable(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Without the official name, one derived from the identifier is stored."""
    flow_id = await _station_step(hass)
    await hass.config_entries.flow.async_configure(flow_id, {CONF_STATION_ID: "C039"})
    mock_client.async_get_location.side_effect = EuskalmetConnectionError("down")
    result = await hass.config_entries.flow.async_configure(
        flow_id,
        {CONF_LOCATION: "ebro_valley/laguardia", CONF_ALERT_ZONE: "core"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"][CONF_LOCATION_NAME] == "Laguardia"
    assert result["options"][CONF_ALERT_ZONE] == "CORE"


async def test_reauth(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """A new key replaces the old one in every entry that shared it."""
    entry = _entry("C03A")
    sibling = _entry("C039")
    other = _entry("C0X2", key="another-key")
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
    entry = _entry()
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
        CONF_LOCATION_NAME: "Barakaldo (official)",
        CONF_ALERT_ZONE: "BIZKAIA_INTERIOR",
        CONF_SCAN_INTERVAL: 15,
    }


async def test_options_flow_same_location(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Keeping the location does not fetch its name again."""
    entry = await _setup(hass)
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
    mock_client.async_get_location.assert_not_called()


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
