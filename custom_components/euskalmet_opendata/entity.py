"""Base entity for the Euskalmet (Open Data) integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import ATTRIBUTION, DOMAIN, MANUFACTURER

if TYPE_CHECKING:
    from .api import Station


def station_device_info(station: Station) -> DeviceInfo:
    """Return the device that groups the entities of a station."""
    return DeviceInfo(
        identifiers={(DOMAIN, station.station_id)},
        name=station.name,
        manufacturer=MANUFACTURER,
        model=station.station_type.capitalize() or None,
        serial_number=station.station_id,
        entry_type=DeviceEntryType.SERVICE,
    )


class EuskalmetEntity[CoordinatorT: DataUpdateCoordinator](
    CoordinatorEntity[CoordinatorT]
):
    """An entity attached to a station device."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: CoordinatorT, station: Station, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{station.station_id}_{key}"
        self._attr_device_info = station_device_info(station)
