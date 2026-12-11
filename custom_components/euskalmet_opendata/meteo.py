"""Quantities derived from the measurements of a station."""

from __future__ import annotations

import math

# Magnus coefficients over water, valid from -45 to 60 °C.
_MAGNUS_A = 17.62
_MAGNUS_B = 243.12


def dew_point(temperature: float, humidity: float) -> float | None:
    """Return the dew point in °C from the temperature (°C) and humidity (%)."""
    if humidity <= 0:
        return None
    humidity = min(humidity, 100.0)
    gamma = math.log(humidity / 100) + _MAGNUS_A * temperature / (
        _MAGNUS_B + temperature
    )
    return _MAGNUS_B * gamma / (_MAGNUS_A - gamma)


def apparent_temperature(
    temperature: float, humidity: float, wind_speed: float
) -> float:
    """Return the apparent temperature in °C.

    Uses the formula of the Australian Bureau of Meteorology (Steadman, 1994)
    without radiation, from the temperature (°C), humidity (%) and wind speed
    (m/s).
    """
    humidity = min(max(humidity, 0.0), 100.0)
    vapour_pressure = (
        humidity / 100 * 6.105 * math.exp(17.27 * temperature / (237.7 + temperature))
    )
    return temperature + 0.33 * vapour_pressure - 0.70 * wind_speed - 4.00
