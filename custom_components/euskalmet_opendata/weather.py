"""Weather entity combining station readings with the location forecast."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING

from homeassistant.components.weather import (
    CoordinatorWeatherEntity,
    Forecast,
    WeatherEntityFeature,
)
from homeassistant.const import (
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import callback
from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .api import LOCAL_TZ
from .condition import condition_for
from .const import ATTRIBUTION, STALE_AFTER
from .coordinator import EuskalmetForecastCoordinator, EuskalmetStationCoordinator
from .entity import station_device_info

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import EuskalmetConfigEntry
    from .api import HourlyForecast

PARALLEL_UPDATES = 0

FORECAST_VALID = timedelta(hours=3)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EuskalmetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the weather entity of a station."""
    data = entry.runtime_data
    async_add_entities(
        [EuskalmetWeather(data.forecast_coordinator, data.station_coordinator)]
    )


class EuskalmetWeather(
    CoordinatorWeatherEntity[
        EuskalmetForecastCoordinator,
        EuskalmetForecastCoordinator,
        EuskalmetForecastCoordinator,
        EuskalmetForecastCoordinator,
    ]
):
    """Current conditions and forecast for a station."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_name = None
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.METERS_PER_SECOND
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )

    def __init__(
        self,
        forecast_coordinator: EuskalmetForecastCoordinator,
        station_coordinator: EuskalmetStationCoordinator,
    ) -> None:
        """Initialize the weather entity."""
        super().__init__(
            forecast_coordinator,
            daily_coordinator=forecast_coordinator,
            hourly_coordinator=forecast_coordinator,
            daily_forecast_valid=FORECAST_VALID,
            hourly_forecast_valid=FORECAST_VALID,
        )
        self.station_coordinator = station_coordinator
        station = station_coordinator.station
        self._attr_unique_id = f"{station.station_id}_weather"
        self._attr_device_info = station_device_info(station)

    async def async_added_to_hass(self) -> None:
        """Also follow the station readings."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.station_coordinator.async_add_listener(self._handle_coordinator_update)
        )

    def _reading(self, measure: str) -> float | None:
        """Return a recent station value, if any."""
        if not self.station_coordinator.last_update_success:
            return None
        measurement = self.station_coordinator.data.measurements.get(measure)
        if measurement is None or dt_util.utcnow() - measurement.time > STALE_AFTER:
            return None
        return measurement.value

    def _current_hour(self) -> HourlyForecast | None:
        now = dt_util.utcnow()
        return next(
            (
                forecast
                for forecast in self.coordinator.data.hourly
                if forecast.time <= now < forecast.time + timedelta(hours=1)
            ),
            None,
        )

    @property
    def condition(self) -> str | None:
        """Return the forecast condition for the current hour or day."""
        is_daytime = is_up(self.hass)
        if forecast := self._current_hour():
            return condition_for(
                forecast.symbol_id, forecast.description, is_daytime=is_daytime
            )
        today = dt_util.now(LOCAL_TZ).date()
        for day in self.coordinator.data.daily:
            if day.day == today:
                return condition_for(
                    day.symbol_id, day.description, is_daytime=is_daytime
                )
        return None

    @property
    def native_temperature(self) -> float | None:
        """Return the temperature measured by the station."""
        return self._reading("measuresForAir/temperature")

    @property
    def humidity(self) -> float | None:
        """Return the humidity measured by the station."""
        value = self._reading("measuresForAir/humidity")
        return None if value is None else min(value, 100.0)

    @property
    def native_pressure(self) -> float | None:
        """Return the pressure measured by the station."""
        return self._reading("measuresForAtmosphere/pressure")

    @property
    def native_wind_speed(self) -> float | None:
        """Return the mean wind speed measured by the station."""
        return self._reading("measuresForWind/mean_speed")

    @property
    def native_wind_gust_speed(self) -> float | None:
        """Return the wind gust measured by the station."""
        return self._reading("measuresForWind/max_speed")

    @property
    def wind_bearing(self) -> float | None:
        """Return the wind direction measured by the station."""
        return self._reading("measuresForWind/mean_direction")

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        """Return the daily forecast from today on."""
        today = dt_util.now(LOCAL_TZ).date()
        return [
            Forecast(
                datetime=datetime.combine(day.day, time(), LOCAL_TZ).isoformat(),
                condition=condition_for(day.symbol_id, day.description),
                native_temperature=day.temperature_max,
                native_templow=day.temperature_min,
            )
            for day in self.coordinator.data.daily
            if day.day >= today
        ]

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        """Return the hourly forecast from the current hour on."""
        start = dt_util.utcnow() - timedelta(hours=1)
        return [
            Forecast(
                datetime=forecast.time.isoformat(),
                condition=condition_for(
                    forecast.symbol_id,
                    forecast.description,
                    is_daytime=is_up(self.hass, forecast.time),
                ),
                native_temperature=forecast.temperature,
                native_precipitation=forecast.precipitation,
                native_wind_speed=forecast.wind_speed,
                wind_bearing=forecast.wind_bearing,
            )
            for forecast in self.coordinator.data.hourly
            if forecast.time > start
        ]
