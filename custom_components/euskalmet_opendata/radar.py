"""Drawing of the precipitation radar images on a base map."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Final

from PIL import Image, ImageDraw, ImageFont

# Bounds of the Kapildui radar images, (south, west) and (north, east), as used
# by Euskalmet's own radar viewer. The images are in Web Mercator.
RADAR_BOUNDS: Final = ((41.864983, -3.7478), (43.655708, -1.2893926))
RADAR_LOCATION: Final = (42.7671, -2.5363)
RADAR_SIZE: Final = 800

# The sea and the land go under the radar image, the lines and labels over it.
BASEMAP: Final = Path(__file__).parent / "radar_basemap.png"
OVERLAY: Final = Path(__file__).parent / "radar_overlay.png"

_TEXT = (240, 244, 248)
_BOX = (16, 29, 43, 200)


def render(frame: bytes, label: str) -> bytes:
    """Return a PNG with a radar frame drawn on the base map and a label.

    The map layers are decoded each time, which takes a few milliseconds,
    rather than kept in memory between the few images drawn per hour.
    """
    with Image.open(BASEMAP) as basemap:
        base = basemap.convert("RGBA")
    with Image.open(io.BytesIO(frame)) as radar:
        layer = radar.convert("RGBA")
    if layer.size != base.size:
        layer = layer.resize(base.size, Image.Resampling.BILINEAR)
    with Image.open(OVERLAY) as overlay:
        lines = overlay.convert("RGBA")
    image = Image.alpha_composite(Image.alpha_composite(base, layer), lines)

    draw = ImageDraw.Draw(image, "RGBA")
    font = ImageFont.load_default(size=20)
    left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
    margin, padding = 12, 8
    box = (
        margin,
        RADAR_SIZE - margin - (bottom - top) - 2 * padding,
        margin + (right - left) + 2 * padding,
        RADAR_SIZE - margin,
    )
    draw.rounded_rectangle(box, radius=6, fill=_BOX)
    draw.text(
        (box[0] + padding - left, box[1] + padding - top), label, font=font, fill=_TEXT
    )

    output = io.BytesIO()
    image.convert("RGB").save(output, format="PNG", compress_level=6)
    return output.getvalue()
