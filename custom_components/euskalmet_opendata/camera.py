"""Precipitation radar camera."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.camera import Camera
from homeassistant.util import dt as dt_util

from .api import LOCAL_TZ, EuskalmetError
from .const import ATTRIBUTION
from .entity import station_device_info
from .radar import render

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import EuskalmetConfigEntry
    from .api import EuskalmetClient, Station

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 0

# A new image covers 10 minutes and is published 10 to 20 minutes later.
RADAR_PUBLISH_DELAY = timedelta(minutes=20)
RADAR_MIN_REFRESH = timedelta(minutes=5)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EuskalmetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the radar camera."""
    data = entry.runtime_data
    async_add_entities([EuskalmetRadarCamera(data.client, data.station)])


class EuskalmetRadarCamera(Camera):
    """The latest precipitation radar image drawn on a map.

    Images are only downloaded when the camera is viewed, and at most once
    per new image.
    """

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_translation_key = "radar"

    def __init__(self, client: EuskalmetClient, station: Station) -> None:
        """Initialize the camera."""
        super().__init__()
        self.content_type = "image/png"
        self._client = client
        self._attr_unique_id = f"{station.station_id}_radar"
        self._attr_device_info = station_device_info(station)
        self._lock = asyncio.Lock()
        self._image: bytes | None = None
        self._image_time: datetime | None = None
        self._checked: datetime | None = None

    def _is_due(self, now: datetime) -> bool:
        if self._checked is not None and now - self._checked < RADAR_MIN_REFRESH:
            return False
        return self._image_time is None or now - self._image_time >= (
            RADAR_PUBLISH_DELAY
        )

    async def async_camera_image(
        self,
        width: int | None = None,  # noqa: ARG002
        height: int | None = None,  # noqa: ARG002
    ) -> bytes | None:
        """Return the latest image, downloading a newer one when due."""
        async with self._lock:
            now = dt_util.utcnow()
            if self._is_due(now):
                self._checked = now
                await self._async_refresh(now)
        return self._image

    async def _async_refresh(self, now: datetime) -> None:
        try:
            frame = await self._client.async_get_radar_frame(now)
        except EuskalmetError as err:
            _LOGGER.debug("Radar image not available: %s", err)
            return
        if frame is None or frame.time == self._image_time:
            return
        label = frame.time.astimezone(LOCAL_TZ).strftime("%d/%m %H:%M")
        self._image = await self.hass.async_add_executor_job(render, frame.image, label)
        self._image_time = frame.time
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the start time of the image shown."""
        return {
            "time": self._image_time.isoformat() if self._image_time else None,
        }
