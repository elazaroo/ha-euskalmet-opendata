"""Data update coordinators for the Euskalmet (Open Data) integration."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetError,
    EuskalmetInvalidKeyError,
    EuskalmetRateLimitError,
    Station,
    StationReadings,
)
from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN, MAX_BACKOFF

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from . import EuskalmetConfigEntry

_LOGGER = logging.getLogger(__name__)


class EuskalmetStationCoordinator(DataUpdateCoordinator[StationReadings]):
    """Fetch the latest readings of a station."""

    config_entry: EuskalmetConfigEntry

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
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {station.station_id}",
            update_interval=timedelta(minutes=minutes),
        )
        self.client = client
        self.station = station
        self._failures = 0

    def _backoff(self) -> float:
        """Return the delay before the next attempt, doubled on each failure."""
        self._failures += 1
        interval = self.update_interval or timedelta(minutes=DEFAULT_SCAN_INTERVAL)
        delay = interval * 2 ** (self._failures - 1)
        return min(delay, MAX_BACKOFF).total_seconds()

    async def _async_update_data(self) -> StationReadings:
        """Fetch the latest readings."""
        try:
            readings = await self.client.async_get_latest_readings(
                self.station.station_id
            )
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
        return readings
