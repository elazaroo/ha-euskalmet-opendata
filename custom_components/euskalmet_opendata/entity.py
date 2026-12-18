"""Base entity for the Euskalmet (Open Data) integration."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt as dt_util

from .api import LOCAL_TZ
from .const import ATTRIBUTION, DOMAIN, MANUFACTURER

if TYPE_CHECKING:
    from .api import Station


def station_device_info(station: Station) -> DeviceInfo:
    """Return the device that groups the entities of a station."""
    return DeviceInfo(
        identifiers={(DOMAIN, station.station_id)},
        name=station.name,
        manufacturer=MANUFACTURER,
        # The API gives the station type only in English, and every station
        # offered is meteorological. None also clears it from older devices.
        model=None,
        serial_number=station.station_id,
        entry_type=DeviceEntryType.SERVICE,
    )


class EuskalmetEntity[CoordinatorT: DataUpdateCoordinator](
    CoordinatorEntity[CoordinatorT]
):
    """An entity attached to a station device."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    # Whether the state depends on the local date, so it changes at midnight.
    _follows_local_day = False
    _unsub_midnight: CALLBACK_TYPE | None = None

    def __init__(self, coordinator: CoordinatorT, station: Station, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{station.station_id}_{key}"
        self._attr_device_info = station_device_info(station)

    async def async_added_to_hass(self) -> None:
        """Update the state at local midnight if it depends on the date."""
        await super().async_added_to_hass()
        if self._follows_local_day:
            self._schedule_midnight()
            self.async_on_remove(self._cancel_midnight)

    @callback
    def _schedule_midnight(self) -> None:
        tomorrow = dt_util.now(LOCAL_TZ).date() + timedelta(days=1)
        self._unsub_midnight = async_track_point_in_utc_time(
            self.hass, self._midnight, datetime.combine(tomorrow, time(), LOCAL_TZ)
        )

    @callback
    def _cancel_midnight(self) -> None:
        if self._unsub_midnight:
            self._unsub_midnight()
            self._unsub_midnight = None

    @callback
    def _midnight(self, _now: datetime) -> None:
        self._schedule_midnight()
        self.async_write_ha_state()
