"""Tests for the weather warning binary sensor."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.const import (
    ATTR_ATTRIBUTION,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.euskalmet_opendata.api import (
    Alert,
    AlertItem,
    EuskalmetConnectionError,
)
from custom_components.euskalmet_opendata.const import (
    ALERT_UPDATE_INTERVAL,
    ATTRIBUTION,
)

from .conftest import NOW, make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

ENTITY_ID = "binary_sensor.zorrotza_weather_warning"
ISSUED = datetime(2026, 12, 10, 5, 0, tzinfo=UTC)
GALE = AlertItem(
    "SEA_COAST_RISK_GALE",
    "Aviso amarillo por galerna.",
    "Abisu horia enbatagatik.",
)
WIND = AlertItem("WIND", "Rachas de viento fuertes.", None)
ALERTS = [
    Alert("BIZKAIA_COAST", date(2026, 12, 10), "YELLOW", ISSUED, (GALE, WIND)),
    Alert("BIZKAIA_COAST", date(2026, 12, 11), "ORANGE", ISSUED, (WIND,)),
    Alert("BIZKAIA_COAST", date(2026, 12, 12), "GREEN", ISSUED, ()),
]


async def _setup(
    hass: HomeAssistant,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
    alerts: list[Alert],
) -> None:
    freezer.move_to(NOW)
    mock_client.async_get_alerts.return_value = alerts
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_no_warnings(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Without warnings the sensor is off."""
    await _setup(hass, mock_client, freezer, [])
    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    # Without a device class the states read as the warning, not as safety.
    assert "device_class" not in state.attributes
    assert state.attributes["zone"] == "bizkaia_coast"
    assert state.attributes["level"] is None
    assert state.attributes["causes"] == []
    assert state.attributes["upcoming"] == []
    assert state.attributes[ATTR_ATTRIBUTION] == ATTRIBUTION
    mock_client.async_get_alerts.assert_awaited_once_with("BIZKAIA_COAST")


async def test_active_warning(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A warning today turns the sensor on and describes it."""
    await _setup(hass, mock_client, freezer, ALERTS)
    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_ON
    assert state.attributes["level"] == "yellow"
    assert state.attributes["causes"] == ["SEA_COAST_RISK_GALE", "WIND"]
    assert state.attributes["description"] == (
        "Aviso amarillo por galerna.\nRachas de viento fuertes."
    )
    assert state.attributes["valid_from"] == "2026-12-10T00:00:00+01:00"
    assert state.attributes["valid_until"] == "2026-12-11T00:00:00+01:00"
    assert state.attributes["issued"] == "2026-12-10T05:00:00+00:00"
    assert state.attributes["upcoming"] == [
        {
            "date": "2026-12-11",
            "level": "orange",
            "causes": ["WIND"],
            "description": "Rachas de viento fuertes.",
        }
    ]


async def test_basque_description(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Basque texts are used when Home Assistant is set to Basque."""
    hass.config.language = "eu"
    await _setup(hass, mock_client, freezer, ALERTS)
    entity_id = er.async_get(hass).async_get_entity_id(
        "binary_sensor", "euskalmet_opendata", "C03A_warning"
    )
    # The entity id follows the Basque name of the sensor.
    assert entity_id == "binary_sensor.zorrotza_abisu_meteorologikoa"
    state = hass.states.get(entity_id)
    assert state.attributes["description"] == (
        "Abisu horia enbatagatik.\nRachas de viento fuertes."
    )


@pytest.mark.parametrize(
    ("language", "off", "on"),
    [
        ("en", "No warning", "Warning active"),
        ("es", "Sin aviso", "Aviso activo"),
        ("eu", "Abisurik ez", "Abisua indarrean"),
    ],
)
async def test_state_names(
    hass: HomeAssistant, language: str, off: str, on: str
) -> None:
    """The states are named after the warning in every language."""
    translations = await async_get_translations(
        hass, language, "entity", ["euskalmet_opendata"]
    )
    key = "component.euskalmet_opendata.entity.binary_sensor.warning.state"
    assert translations[f"{key}.off"] == off
    assert translations[f"{key}.on"] == on


async def test_green_level(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A green level today is not a warning."""
    alert = Alert("BIZKAIA_COAST", date(2026, 12, 10), "GREEN", None, ())
    await _setup(hass, mock_client, freezer, [alert])
    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    assert state.attributes["level"] == "green"
    assert state.attributes["description"] is None
    assert state.attributes["issued"] is None


@pytest.mark.parametrize("days", [1, -1])
async def test_warning_other_day(
    hass: HomeAssistant,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
    days: int,
) -> None:
    """Warnings for other days do not turn the sensor on."""
    alert = Alert(
        "BIZKAIA_COAST", date(2026, 12, 10) + timedelta(days=days), "RED", None, ()
    )
    await _setup(hass, mock_client, freezer, [alert])
    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    assert len(state.attributes["upcoming"]) == (1 if days > 0 else 0)


async def test_update_failure(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """The sensor is unavailable while warnings cannot be fetched."""
    await _setup(hass, mock_client, freezer, ALERTS)
    mock_client.async_get_alerts.side_effect = EuskalmetConnectionError("down")
    freezer.tick(ALERT_UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE


@pytest.mark.parametrize(
    ("alerts", "levels"),
    [
        (ALERTS, ("yellow", "orange")),
        ([], ("none", "none")),
        (
            [Alert("BIZKAIA_COAST", date(2026, 12, 10), "PURPLE", None, ())],
            (STATE_UNKNOWN, "none"),
        ),
    ],
)
async def test_warning_level_sensors(
    hass: HomeAssistant,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
    alerts: list[Alert],
    levels: tuple[str, str],
) -> None:
    """The warning level of today and tomorrow is exposed as a sensor."""
    freezer.move_to(NOW)
    mock_client.async_get_alerts.return_value = alerts
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    level = hass.states.get("sensor.zorrotza_warning_level")
    tomorrow = hass.states.get("sensor.zorrotza_warning_level_tomorrow")
    assert (level.state, tomorrow.state) == levels
    assert level.attributes["options"] == ["none", "yellow", "orange", "red"]


async def test_day_changes_at_local_midnight(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """At local midnight tomorrow's warning applies without a new download."""
    mock_client.async_get_alerts.return_value = [ALERTS[1]]
    # 23:50 local time on 10 December.
    freezer.move_to(datetime(2026, 12, 10, 22, 50, tzinfo=UTC))
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_OFF
    level = "sensor.zorrotza_warning_level"
    assert hass.states.get(level).state == "none"

    freezer.move_to(datetime(2026, 12, 10, 23, 0, 1, tzinfo=UTC))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_ON
    assert hass.states.get(level).state == "orange"
    mock_client.async_get_alerts.assert_awaited_once()
