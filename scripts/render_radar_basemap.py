"""Render the map layers drawn under and over the precipitation radar images.

The map covers the bounds Euskalmet uses for the Kapildui radar images, in
Web Mercator, at the size of the images (800 x 800 pixels). It is drawn from
Natural Earth data, which is in the public domain:

    https://github.com/nvkelso/natural-earth-vector/tree/master/geojson

Download these files into a folder and pass it as the only argument:

    ne_10m_land.geojson
    ne_10m_lakes.geojson
    ne_10m_admin_0_boundary_lines_land.geojson
    ne_10m_admin_1_states_provinces_lines.geojson

Two images are written to the integration folder: the base map, with the sea
and the land, goes under the radar image, and the lines and labels go over it
so that rain does not hide them. They only need to be rendered again to change
the style.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parents[1]))

from custom_components.euskalmet_opendata.radar import (
    BASEMAP,
    OVERLAY,
    RADAR_BOUNDS,
    RADAR_LOCATION,
    RADAR_SIZE,
)

SCALE = 2  # Drawn at twice the size and scaled down for smooth edges.

SEA = (16, 29, 43)
LAND = (34, 44, 55)
PROVINCE = (58, 70, 84)
BORDER = (104, 120, 137)
COAST = (78, 94, 112)
RANGE = (48, 60, 74)
TEXT = (201, 211, 221)
HALO = (16, 29, 43)

CITIES = (
    ("Bilbao", 43.2630, -2.9350),
    ("Donostia", 43.3183, -1.9812),
    ("Vitoria-Gasteiz", 42.8467, -2.6716),
    ("Iruñea", 42.8125, -1.6458),
    ("Logroño", 42.4627, -2.4450),
    ("Burgos", 42.3439, -3.6969),
    ("Baiona", 43.4929, -1.4748),
)


def _mercator(lat: float) -> float:
    lat = max(min(lat, 85.0), -85.0)
    return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _project(lon: float, lat: float) -> tuple[float, float]:
    (south, west), (north, east) = RADAR_BOUNDS
    size = RADAR_SIZE * SCALE
    x = (lon - west) / (east - west) * size
    top, bottom = _mercator(north), _mercator(south)
    y = (top - _mercator(lat)) / (top - bottom) * size
    return x, y


def _rings(geometry: dict[str, Any]) -> list[list[tuple[float, float]]]:
    kind, coords = geometry["type"], geometry["coordinates"]
    if kind == "Polygon":
        return [[_project(*point[:2]) for point in ring] for ring in coords]
    if kind == "MultiPolygon":
        return [
            [_project(*point[:2]) for point in ring]
            for polygon in coords
            for ring in polygon
        ]
    if kind == "LineString":
        return [[_project(*point[:2]) for point in coords]]
    if kind == "MultiLineString":
        return [[_project(*point[:2]) for point in line] for line in coords]
    return []


def _visible(ring: list[tuple[float, float]]) -> bool:
    size = RADAR_SIZE * SCALE
    xs = [x for x, _ in ring]
    ys = [y for _, y in ring]
    return max(xs) >= 0 and min(xs) <= size and max(ys) >= 0 and min(ys) <= size


def _layer(folder: Path, name: str) -> list[list[tuple[float, float]]]:
    data = json.loads((folder / f"{name}.geojson").read_text(encoding="utf-8"))
    return [
        ring
        for feature in data["features"]
        if feature.get("geometry")
        for ring in _rings(feature["geometry"])
        if len(ring) > 1 and _visible(ring)
    ]


def _label(
    draw: ImageDraw.ImageDraw,
    position: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
) -> None:
    """Draw a label, adding the tilde of "ñ", which the default font lacks."""
    plain = text.replace("ñ", "n")
    style = {"font": font, "anchor": "lm", "stroke_width": 2 * SCALE}
    draw.text(position, plain, fill=TEXT, stroke_fill=HALO, **style)
    x, y = position
    for index, char in enumerate(text):
        if char != "ñ":
            continue
        start = x + draw.textlength(plain[:index], font=font)
        width = draw.textlength("n", font=font)
        top = y - font.size * 0.5
        draw.line(
            [
                (start + width * 0.15, top + SCALE),
                (start + width * 0.4, top - SCALE),
                (start + width * 0.6, top + SCALE),
                (start + width * 0.85, top - SCALE),
            ],
            fill=TEXT,
            width=SCALE,
            joint="curve",
        )


def render(folder: Path) -> tuple[Image.Image, Image.Image]:
    """Draw the base map and the lines and labels over it."""
    size = RADAR_SIZE * SCALE
    base = Image.new("RGB", (size, size), SEA)
    draw = ImageDraw.Draw(base)
    land = _layer(folder, "ne_10m_land")
    for ring in land:
        draw.polygon(ring, fill=LAND)
    for ring in _layer(folder, "ne_10m_lakes"):
        draw.polygon(ring, fill=SEA)

    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for ring in land:
        draw.line(ring, fill=COAST, width=3)
    for ring in _layer(folder, "ne_10m_admin_1_states_provinces_lines"):
        draw.line(ring, fill=PROVINCE, width=2)
    for ring in _layer(folder, "ne_10m_admin_0_boundary_lines_land"):
        draw.line(ring, fill=BORDER, width=4)

    draw.ellipse((2, 2, size - 3, size - 3), outline=RANGE, width=2)

    font = ImageFont.load_default(size=13 * SCALE)
    lat, lon = RADAR_LOCATION
    x, y = _project(lon, lat)
    arm = 5 * SCALE
    draw.line((x - arm, y, x + arm, y), fill=TEXT, width=SCALE)
    draw.line((x, y - arm, x, y + arm), fill=TEXT, width=SCALE)
    for name, lat, lon in CITIES:
        x, y = _project(lon, lat)
        radius = 3 * SCALE
        draw.ellipse(
            (x - radius, y - radius, x + radius, y + radius),
            fill=TEXT,
            outline=HALO,
            width=SCALE,
        )
        _label(draw, (x + 2 * radius, y), name, font)

    return (
        base.resize((RADAR_SIZE, RADAR_SIZE), Image.Resampling.LANCZOS),
        overlay.resize((RADAR_SIZE, RADAR_SIZE), Image.Resampling.LANCZOS),
    )


def main() -> None:
    """Render the map layers and write them next to the integration code."""
    if len(sys.argv) != 2:  # noqa: PLR2004
        sys.exit(__doc__)
    base, overlay = render(Path(sys.argv[1]))
    base.quantize(colors=64).save(BASEMAP, optimize=True)
    overlay.quantize(colors=64, method=Image.Quantize.FASTOCTREE).save(
        OVERLAY, optimize=True
    )
    for path in (BASEMAP, OVERLAY):
        print(f"Written {path} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
