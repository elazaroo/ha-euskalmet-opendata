"""Tests for the precipitation radar camera and its drawing."""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.components.camera import async_get_image
from homeassistant.exceptions import HomeAssistantError
from PIL import Image

from custom_components.euskalmet_opendata.api import (
    EuskalmetConnectionError,
    RadarFrame,
)
from custom_components.euskalmet_opendata.radar import RADAR_SIZE, render

from .conftest import NOW, make_entry

if TYPE_CHECKING:
    from unittest.mock import MagicMock

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

ENTITY_ID = "camera.zorrotza_precipitation_radar"


def make_png(size: int = RADAR_SIZE) -> bytes:
    """Return a transparent PNG with one blue square of rain."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    image.paste((0, 0, 255, 255), (10, 10, 30, 30))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


FRAME = RadarFrame(datetime(2026, 12, 10, 6, 0, tzinfo=UTC), make_png())


@pytest.fixture
async def camera(
    hass: HomeAssistant, mock_client: MagicMock, freezer: FrozenDateTimeFactory
) -> MagicMock:
    """Set up a station whose radar returns one frame."""
    freezer.move_to(NOW)
    mock_client.async_get_radar_frame.return_value = FRAME
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return mock_client.async_get_radar_frame


def test_render_draws_on_the_base_map() -> None:
    """The radar frame is drawn over the map, scaled to its size."""
    output = Image.open(io.BytesIO(render(make_png(400), "10/12 07:00")))
    assert output.size == (RADAR_SIZE, RADAR_SIZE)
    assert output.getpixel((30, 30))[2] > 200
    assert output.getpixel((400, 100)) != output.getpixel((30, 30))


def test_render_keeps_labels_over_rain() -> None:
    """Lines and city names stay visible over rain that covers the whole map."""
    rain = (0, 200, 0)
    image = Image.new("RGBA", (RADAR_SIZE, RADAR_SIZE), (*rain, 255))
    frame = io.BytesIO()
    image.save(frame, format="PNG")
    output = Image.open(io.BytesIO(render(frame.getvalue(), "10/12 07:00")))
    # Away from the label of the time, rain is the only colour without overlay.
    pixels = output.crop((0, 0, RADAR_SIZE, 700)).convert("RGB").get_flattened_data()
    covered = sum(pixel != rain for pixel in pixels)
    assert covered > 5000


async def test_radar_not_downloaded_until_viewed(camera: MagicMock) -> None:
    """Setting up the camera downloads nothing."""
    camera.assert_not_called()


async def test_radar_image(
    hass: HomeAssistant, camera: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """The image is downloaded on demand and reused until a new one is due."""
    image = await async_get_image(hass, ENTITY_ID)
    assert image.content_type == "image/png"
    assert image.content.startswith(b"\x89PNG")
    assert hass.states.get(ENTITY_ID).attributes["time"] == FRAME.time.isoformat()

    freezer.tick(timedelta(minutes=4))
    await async_get_image(hass, ENTITY_ID)
    assert camera.call_count == 1

    # 06:00 is older than the publication delay, so a newer image is due.
    freezer.tick(timedelta(minutes=2))
    newer = RadarFrame(FRAME.time + timedelta(minutes=30), make_png())
    camera.return_value = newer
    await async_get_image(hass, ENTITY_ID)
    assert camera.call_count == 2
    assert hass.states.get(ENTITY_ID).attributes["time"] == newer.time.isoformat()

    # 06:30 is still recent enough, so nothing is downloaded.
    freezer.tick(timedelta(minutes=6))
    await async_get_image(hass, ENTITY_ID)
    assert camera.call_count == 2


async def test_radar_keeps_image_on_error(
    hass: HomeAssistant, camera: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A failed download keeps showing the previous image."""
    first = await async_get_image(hass, ENTITY_ID)
    camera.side_effect = EuskalmetConnectionError("down")
    freezer.tick(timedelta(minutes=30))
    assert (await async_get_image(hass, ENTITY_ID)).content == first.content

    camera.side_effect = None
    camera.return_value = FRAME
    freezer.tick(timedelta(minutes=30))
    assert (await async_get_image(hass, ENTITY_ID)).content == first.content
    assert camera.call_count == 3


async def test_radar_without_images(hass: HomeAssistant, camera: MagicMock) -> None:
    """Without any image the camera has nothing to show."""
    camera.return_value = None
    with pytest.raises(HomeAssistantError):
        await async_get_image(hass, ENTITY_ID)
    assert hass.states.get(ENTITY_ID).attributes["time"] is None
