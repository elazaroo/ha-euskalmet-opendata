"""Data update coordinators for the Euskalmet (Open Data) integration."""

from __future__ import annotations

import asyncio
import logging
from abc import abstractmethod
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import (
    TimestampDataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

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
    PollenCount,
    SeaForecast,
    Station,
    StationReadings,
    Tide,
)
from .const import (
    ALERT_UPDATE_INTERVAL,
    COAST_UPDATE_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    FORECAST_UPDATE_INTERVAL,
    MAX_BACKOFF,
    NOT_REPORTING_AFTER,
    POLLEN_UPDATE_INTERVAL,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from . import EuskalmetConfigEntry

_LOGGER = logging.getLogger(__name__)


def not_reporting_issue_id(entry_id: str) -> str:
    """Return the id of the repair issue raised when a station goes silent."""
    return f"station_not_reporting_{entry_id}"


@callback
def async_report_not_reporting(
    hass: HomeAssistant, entry: EuskalmetConfigEntry, station: str
) -> None:
    """Raise the repair issue of a station that sends no readings."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        not_reporting_issue_id(entry.entry_id),
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="station_not_reporting",
        translation_placeholders={"station": station},
    )


async def async_key_rejected(client: EuskalmetClient) -> bool:
    """Return whether the key itself is refused, not just one request.

    A refused key stops the updates until it is replaced, so a single
    refusal is checked first.
    """
    try:
        await client.async_validate()
    except EuskalmetAuthenticationError:
        return True
    except EuskalmetError:
        return False
    return False


@dataclass(frozen=True, slots=True)
class ForecastData:
    """The daily and hourly forecast of a location."""

    daily: list[DailyForecast]
    hourly: list[HourlyForecast]


@dataclass(frozen=True, slots=True)
class CoastData:
    """The forecast for the coast and the tides of the nearest port."""

    sea: SeaForecast | None
    tides: list[Tide]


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

    async def async_optional_first_refresh(self, empty: DataT) -> None:
        """Refresh for the first time, starting with no data if that fails.

        Only the station is needed to set up an entry; this data appears
        once the API provides it.
        """
        await self.async_refresh()
        if self.data is None:
            self.data = empty

    async def _async_update_data(self) -> DataT:
        """Fetch the data and translate errors for Home Assistant."""
        try:
            data = await self._async_fetch()
        except EuskalmetInvalidKeyError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except EuskalmetAuthenticationError as err:
            if await async_key_rejected(self.client):
                raise ConfigEntryAuthFailed(
                    translation_domain=DOMAIN, translation_key="invalid_auth"
                ) from err
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                retry_after=self._backoff(),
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
        """Fetch the latest readings and report a station that went silent."""
        readings = await self.client.async_get_latest_readings(self.station.station_id)
        issue_id = not_reporting_issue_id(self.config_entry.entry_id)
        if readings.time and dt_util.utcnow() - readings.time < NOT_REPORTING_AFTER:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        else:
            async_report_not_reporting(self.hass, self.config_entry, self.station.name)
        return readings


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
            hass, entry, client, f"warnings {zone_id}", ALERT_UPDATE_INTERVAL
        )
        self.zone_id = zone_id

    async def _async_fetch(self) -> list[Alert]:
        """Fetch the warnings issued today."""
        return await self.client.async_get_alerts(self.zone_id)


class EuskalmetOnDemandCoordinator[DataT](EuskalmetCoordinator[DataT]):
    """A coordinator that fetches nothing until an enabled entity is added."""

    _started = False

    @property
    def started(self) -> bool:
        """Return whether an enabled entity has asked for the data."""
        return self._started

    @callback
    def async_start(self) -> None:
        """Fetch the first data once an enabled entity is added."""
        if self._started:
            return
        self._started = True
        self.config_entry.async_create_background_task(
            self.hass, self.async_refresh(), self.name
        )


class EuskalmetCoastCoordinator(EuskalmetOnDemandCoordinator[CoastData]):
    """Fetch the coast forecast and the tides of the nearest port."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EuskalmetConfigEntry,
        client: EuskalmetClient,
        tide_location: str,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, entry, client, "coast", COAST_UPDATE_INTERVAL)
        self.tide_location = tide_location

    async def _async_fetch(self) -> CoastData:
        """Fetch today's forecast for the coast and the next tides."""
        sea, tides = await asyncio.gather(
            self.client.async_get_sea_forecast(),
            self.client.async_get_tides(self.tide_location),
        )
        return CoastData(sea, tides)


class EuskalmetPollenCoordinator(EuskalmetOnDemandCoordinator[PollenCount | None]):
    """Fetch the latest pollen count of the nearest pollen trap."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EuskalmetConfigEntry,
        client: EuskalmetClient,
        municipality_id: str,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, entry, client, "pollen", POLLEN_UPDATE_INTERVAL)
        self.municipality_id = municipality_id

    async def _async_fetch(self) -> PollenCount | None:
        """Fetch the latest daily count."""
        return await self.client.async_get_pollen(self.municipality_id)
