"""Tests for the weather entity."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SUNNY,
    ATTR_WEATHER_APPARENT_TEMPERATURE,
    ATTR_WEATHER_DEW_POINT,
    ATTR_WEATHER_HUMIDITY,
    ATTR_WEATHER_PRESSURE,
    ATTR_WEATHER_TEMPERATURE,
    ATTR_WEATHER_WIND_BEARING,
    SERVICE_GET_FORECASTS,
)
from homeassistant.components.weather import (
    DOMAIN as WEATHER_DOMAIN,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.euskalmet_opendata.api import (
    EuskalmetConnectionError,
    Measurement,
    StationReadings,
)
from custom_components.euskalmet_opendata.const import (
    ATTRIBUTION,
    FORECAST_UPDATE_INTERVAL,
    STALE_AFTER,
)

from .conftest import NOW, load_fixture, make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

ENTITY_ID = "weather.zorrotza"
READINGS = StationReadings.from_api(
    "C03A", date(2026, 12, 10), load_fixture("readings_C03A.json")
)


@pytest.fixture
async def entry(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> MockConfigEntry:
    """Set up a station in central Bilbao at a fixed time."""
    hass.config.latitude = 43.2630
    hass.config.longitude = -2.9350
    freezer.move_to(NOW)
    mock_client.async_get_latest_readings.return_value = READINGS
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _forecast(hass: HomeAssistant, kind: str) -> list[dict]:
    response = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": ENTITY_ID, "type": kind},
        blocking=True,
        return_response=True,
    )
    return response[ENTITY_ID]["forecast"]


@pytest.mark.usefixtures("entry")
async def test_current_weather(hass: HomeAssistant) -> None:
    """The state comes from the forecast and the values from the station."""
    state = hass.states.get(ENTITY_ID)
    assert state is not None
    # The hour starting at 06:00 UTC is "Despejado", before sunrise.
    assert state.state == ATTR_CONDITION_CLEAR_NIGHT
    assert state.attributes[ATTR_WEATHER_TEMPERATURE] == 8.4
    assert state.attributes[ATTR_WEATHER_HUMIDITY] == 100
    assert state.attributes[ATTR_WEATHER_PRESSURE] == 1030.0
    assert state.attributes[ATTR_WEATHER_WIND_BEARING] == 135.0
    assert state.attributes[ATTR_WEATHER_DEW_POINT] == 8.4
    assert state.attributes[ATTR_WEATHER_APPARENT_TEMPERATURE] == 5.7
    assert state.attributes[ATTR_ATTRIBUTION] == ATTRIBUTION


@pytest.mark.usefixtures("entry")
async def test_daily_forecast(hass: HomeAssistant) -> None:
    """The daily forecast starts today, in local time."""
    forecast = await _forecast(hass, "daily")
    assert forecast == [
        {
            "datetime": "2026-12-10T00:00:00+01:00",
            "condition": "cloudy",
            "temperature": 10.9,
            "templow": 6.8,
        },
        {
            "datetime": "2026-12-11T00:00:00+01:00",
            "condition": "rainy",
            "temperature": 12.3,
            "templow": 7.1,
        },
        {
            "datetime": "2026-12-12T00:00:00+01:00",
            "condition": "lightning-rainy",
            "temperature": None,
        },
    ]


@pytest.mark.usefixtures("entry")
async def test_hourly_forecast(hass: HomeAssistant) -> None:
    """The hourly forecast starts at the current hour."""
    forecast = await _forecast(hass, "hourly")
    assert [(item["datetime"], item["condition"]) for item in forecast] == [
        ("2026-12-10T06:00:00+00:00", "clear-night"),
        ("2026-12-10T07:00:00+00:00", "rainy"),
        ("2026-12-10T12:00:00+00:00", "sunny"),
    ]
    assert forecast[1]["precipitation"] == 0.4
    assert forecast[1]["temperature"] == 8.5
    assert forecast[1]["wind_bearing"] == 150
    assert forecast[1]["wind_speed"] == 14.4


async def test_condition_from_daily(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Without an hourly forecast for now, today's forecast is used."""
    mock_client.async_get_hourly_forecast.return_value = []
    hass.config.latitude = 43.2630
    hass.config.longitude = -2.9350
    freezer.move_to(NOW)
    mock_client.async_get_latest_readings.return_value = READINGS
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == ATTR_CONDITION_CLOUDY


async def test_no_forecast_for_today(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Without any forecast for now, the condition is unknown."""
    freezer.move_to(NOW + timedelta(days=10))
    mock_client.async_get_latest_readings.return_value = READINGS
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state.state == "unknown"
    assert ATTR_WEATHER_TEMPERATURE not in state.attributes


async def test_no_forecast_published(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Without a published forecast the station still loads."""
    mock_client.async_get_daily_forecast.return_value = []
    mock_client.async_get_hourly_forecast.return_value = []
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("weather.zorrotza").state == "unavailable"


@pytest.mark.usefixtures("entry")
async def test_station_updates(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Station values follow their coordinator and are dropped when stale."""
    measurements = dict(READINGS.measurements)
    del measurements["measuresForAtmosphere/pressure"]
    mock_client.async_get_latest_readings.return_value = StationReadings(
        "C03A", measurements
    )
    freezer.tick(timedelta(minutes=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert ATTR_WEATHER_PRESSURE not in state.attributes
    assert state.attributes[ATTR_WEATHER_TEMPERATURE] == 8.4

    freezer.move_to(READINGS.time + STALE_AFTER + timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert ATTR_WEATHER_TEMPERATURE not in state.attributes
    assert ATTR_WEATHER_DEW_POINT not in state.attributes
    assert ATTR_WEATHER_APPARENT_TEMPERATURE not in state.attributes


@pytest.mark.usefixtures("entry")
async def test_station_failure(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A failing station keeps the forecast but drops measured values."""
    mock_client.async_get_latest_readings.side_effect = EuskalmetConnectionError("x")
    freezer.tick(timedelta(minutes=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    state = hass.states.get(ENTITY_ID)
    assert state.state == ATTR_CONDITION_CLEAR_NIGHT
    assert ATTR_WEATHER_TEMPERATURE not in state.attributes


@pytest.mark.usefixtures("entry")
async def test_forecast_failure(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A failing forecast makes the entity unavailable."""
    mock_client.async_get_daily_forecast.side_effect = EuskalmetConnectionError("x")
    freezer.tick(FORECAST_UPDATE_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE


def _readings(time: datetime, **values: float) -> StationReadings:
    """Return readings of some measures, all taken at one time."""
    measurements = {
        f"{group}/{name}": Measurement(group, name, "R0", value, time)
        for key, value in values.items()
        for group, name in [key.split("__")]
    }
    series = {key: ((time, m.value),) for key, m in measurements.items()}
    return StationReadings("C03A", measurements, series)


async def _condition_at(
    hass: HomeAssistant,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
    now: datetime,
    readings: StationReadings,
) -> str:
    freezer.move_to(now)
    mock_client.async_get_latest_readings.return_value = readings
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return hass.states.get(ENTITY_ID).state


async def test_condition_rain_measured(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Rain measured by the station wins over a clear forecast."""
    readings = _readings(
        NOW - timedelta(minutes=13),
        measuresForAir__temperature=8.4,
        measuresForWater__precipitation=0.3,
    )
    state = await _condition_at(hass, mock_client, freezer, NOW, readings)
    assert state == ATTR_CONDITION_RAINY


@pytest.mark.parametrize(
    ("irradiance", "expected"),
    [(61.4, ATTR_CONDITION_CLOUDY), (330, ATTR_CONDITION_SUNNY)],
)
async def test_condition_from_irradiance(
    hass: HomeAssistant,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
    irradiance: float,
    expected: str,
) -> None:
    """In daylight the measured light corrects a clear forecast."""
    now = NOW.replace(hour=12, minute=33)
    readings = _readings(
        now - timedelta(minutes=13),
        measuresForAir__temperature=11.0,
        measuresForWater__precipitation=0.0,
        measuresForSun__irradiance=irradiance,
    )
    state = await _condition_at(hass, mock_client, freezer, now, readings)
    assert state == expected


async def test_condition_old_irradiance(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """Light measured too long ago leaves the forecast alone."""
    now = NOW.replace(hour=12, minute=33)
    readings = _readings(
        now - timedelta(minutes=45),
        measuresForAir__temperature=11.0,
        measuresForSun__irradiance=20,
    )
    state = await _condition_at(hass, mock_client, freezer, now, readings)
    assert state == ATTR_CONDITION_SUNNY
