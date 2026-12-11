"""Data update coordinators for the Euskalmet (Open Data) integration."""

from __future__ import annotations

import asyncio
import logging
from abc import abstractmethod
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    TimestampDataUpdateCoordinator,
    UpdateFailed,
)

from .api import (
    Alert,
    DailyForecast,
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetError,
    EuskalmetInvalidKeyError,
    EuskalmetRateLimitError,
    HourlyForecast,
    Location,
    Station,
    StationReadings,
)
from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    FORECAST_UPDATE_INTERVAL,
    MAX_BACKOFF,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from . import EuskalmetConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ForecastData:
    """The daily and hourly forecast of a location."""

    daily: list[DailyForecast]
    hourly: list[HourlyForecast]


class EuskalmetCoordinator[DataT](TimestampDataUpdateCoordinator[DataT]):
    """Base coordinator mapping API errors and backing off on failures."""

    config_entry: EuskalmetConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EuskalmetConfigEntry,
        client: EuskalmetClient,
        name: str,
        update_interval: timedelta,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {name}",
            update_interval=update_interval,
        )
        self.client = client
        self._failures = 0

    @abstractmethod
    async def _async_fetch(self) -> DataT:
        """Fetch the data from the API."""

    def _backoff(self) -> float:
        """Return the delay before the next attempt, doubled on each failure."""
        self._failures += 1
        interval = self.update_interval or timedelta(minutes=DEFAULT_SCAN_INTERVAL)
        delay = interval * 2 ** (self._failures - 1)
        return min(delay, MAX_BACKOFF).total_seconds()

    async def _async_update_data(self) -> DataT:
        """Fetch the data and translate errors for Home Assistant."""
        try:
            data = await self._async_fetch()
        except (EuskalmetInvalidKeyError, EuskalmetAuthenticationError) as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except EuskalmetRateLimitError as err:
            delay = self._backoff()
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                retry_after=max(delay, err.retry_after or 0),
            ) from err
        except EuskalmetError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                retry_after=self._backoff(),
            ) from err
        self._failures = 0
        return data


class EuskalmetStationCoordinator(EuskalmetCoordinator[StationReadings]):
    """Fetch the latest readings of a station."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EuskalmetConfigEntry,
        client: EuskalmetClient,
        station: Station,
    ) -> None:
        """Initialize the coordinator."""
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass, entry, client, station.station_id, timedelta(minutes=minutes)
        )
        self.station = station

    async def _async_fetch(self) -> StationReadings:
        """Fetch the latest readings."""
        return await self.client.async_get_latest_readings(self.station.station_id)


class EuskalmetForecastCoordinator(EuskalmetCoordinator[ForecastData]):
    """Fetch the daily and hourly forecast of a location."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EuskalmetConfigEntry,
        client: EuskalmetClient,
        location: Location,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            entry,
            client,
            f"forecast {location.location_id}",
            FORECAST_UPDATE_INTERVAL,
        )
        self.location = location

    async def _async_fetch(self) -> ForecastData:
        """Fetch the forecast, failing when none is published."""
        daily, hourly = await asyncio.gather(
            self.client.async_get_daily_forecast(self.location),
            self.client.async_get_hourly_forecast(self.location),
        )
        if not daily and not hourly:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="no_forecast")
        return ForecastData(daily, hourly)


class EuskalmetAlertCoordinator(EuskalmetCoordinator[list[Alert]]):
    """Fetch the weather warnings of a zone."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EuskalmetConfigEntry,
        client: EuskalmetClient,
        zone_id: str,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass, entry, client, f"warnings {zone_id}", FORECAST_UPDATE_INTERVAL
        )
        self.zone_id = zone_id

    async def _async_fetch(self) -> list[Alert]:
        """Fetch the warnings issued today."""
        return await self.client.async_get_alerts(self.zone_id)
