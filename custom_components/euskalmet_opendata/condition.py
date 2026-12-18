"""Map Euskalmet weather symbols to Home Assistant conditions."""

from __future__ import annotations

import math
import unicodedata

from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_FOG,
    ATTR_CONDITION_HAIL,
    ATTR_CONDITION_LIGHTNING,
    ATTR_CONDITION_LIGHTNING_RAINY,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_POURING,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SNOWY,
    ATTR_CONDITION_SNOWY_RAINY,
    ATTR_CONDITION_SUNNY,
    ATTR_CONDITION_WINDY,
)

# Symbols whose meaning is confirmed by the descriptions the API returns.
SYMBOL_CONDITIONS: dict[str, str] = {
    "00": ATTR_CONDITION_SUNNY,
    "01": ATTR_CONDITION_PARTLYCLOUDY,
    "02": ATTR_CONDITION_PARTLYCLOUDY,
    "03": ATTR_CONDITION_CLOUDY,
    "04": ATTR_CONDITION_CLOUDY,
    "10": ATTR_CONDITION_RAINY,
    "12": ATTR_CONDITION_RAINY,
}

_RAIN = ("lluvia", "chubasco", "llovizna")

# Checked in order against the Spanish description of other symbols.
_KEYWORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("granizo", "pedrisco"), ATTR_CONDITION_HAIL),
    (("niebla", "bruma", "neblina"), ATTR_CONDITION_FOG),
    (("fuerte", "intens", "aguacero", "torrencial"), ATTR_CONDITION_POURING),
    (_RAIN, ATTR_CONDITION_RAINY),
    (("despejado", "soleado"), ATTR_CONDITION_SUNNY),
    (
        ("poco nuboso", "parcialmente", "intervalos", "claros"),
        ATTR_CONDITION_PARTLYCLOUDY,
    ),
    (("nuboso", "cubierto", "nubes"), ATTR_CONDITION_CLOUDY),
    (("viento",), ATTR_CONDITION_WINDY),
)


def _normalize(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return ascii_text.lower()


def _from_description(description: str) -> str | None:
    """Return the condition described by a Spanish weather description."""
    text = _normalize(description)
    rain = any(word in text for word in _RAIN)
    if "tormenta" in text:
        return ATTR_CONDITION_LIGHTNING_RAINY if rain else ATTR_CONDITION_LIGHTNING
    if "aguanieve" in text:
        return ATTR_CONDITION_SNOWY_RAINY
    if "nieve" in text or "nevada" in text:
        return ATTR_CONDITION_SNOWY_RAINY if rain else ATTR_CONDITION_SNOWY
    for words, condition in _KEYWORDS:
        if condition == ATTR_CONDITION_POURING and not rain:
            continue
        if any(word in text for word in words):
            return condition
    return None


def condition_for(
    symbol_id: str | None, description: str | None, *, is_daytime: bool = True
) -> str | None:
    """Return the Home Assistant condition of a forecast symbol."""
    condition = SYMBOL_CONDITIONS.get(symbol_id or "")
    if condition is None and description:
        condition = _from_description(description)
    if condition == ATTR_CONDITION_SUNNY and not is_daytime:
        return ATTR_CONDITION_CLEAR_NIGHT
    return condition


# Conditions that already describe falling rain, snow or hail.
_PRECIPITATION = frozenset(
    {
        ATTR_CONDITION_HAIL,
        ATTR_CONDITION_LIGHTNING_RAINY,
        ATTR_CONDITION_POURING,
        ATTR_CONDITION_RAINY,
        ATTR_CONDITION_SNOWY,
        ATTR_CONDITION_SNOWY_RAINY,
    }
)
# Conditions that only describe how cloudy the sky is.
_SKY = frozenset(
    {ATTR_CONDITION_SUNNY, ATTR_CONDITION_PARTLYCLOUDY, ATTR_CONDITION_CLOUDY}
)
# Below this sun elevation the clear-sky estimate is too rough to use.
MIN_SUN_ELEVATION = 10.0
_CLOUDY_BELOW = 0.3
_PARTLY_CLOUDY_BELOW = 0.65


def clear_sky_irradiance(sun_elevation: float) -> float:
    """Return the irradiance of a clear sky in W/m² (Haurwitz model)."""
    sine = math.sin(math.radians(sun_elevation))
    if sine <= 0:
        return 0.0
    return 1098 * sine * math.exp(-0.057 / sine)


def observed_condition(
    forecast: str | None,
    *,
    precipitation: float | None,
    irradiance: float | None,
    sun_elevation: float | None,
) -> str | None:
    """Correct the forecast condition with what the station measures.

    Rain measured by the station wins over a forecast without rain. In daylight,
    the measured irradiance against that of a clear sky tells how cloudy it is,
    which replaces a forecast that only describes the sky.
    """
    if precipitation:
        return forecast if forecast in _PRECIPITATION else ATTR_CONDITION_RAINY
    if (
        (forecast is None or forecast in _SKY)
        and irradiance is not None
        and sun_elevation is not None
        and sun_elevation >= MIN_SUN_ELEVATION
    ):
        clearness = irradiance / clear_sky_irradiance(sun_elevation)
        if clearness < _CLOUDY_BELOW:
            return ATTR_CONDITION_CLOUDY
        if clearness < _PARTLY_CLOUDY_BELOW:
            return ATTR_CONDITION_PARTLYCLOUDY
        return ATTR_CONDITION_SUNNY
    return forecast
