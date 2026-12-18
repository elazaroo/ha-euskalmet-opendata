"""Tests for mapping Euskalmet weather symbols to conditions."""

from __future__ import annotations

import pytest

from custom_components.euskalmet_opendata.condition import (
    clear_sky_irradiance,
    condition_for,
    observed_condition,
)


@pytest.mark.parametrize(
    ("symbol", "description", "expected"),
    [
        ("00", "Despejado", "sunny"),
        ("01", None, "partlycloudy"),
        ("02", "Parcialmente nuboso", "partlycloudy"),
        ("03", "Nuboso", "cloudy"),
        ("04", "Muy nuboso", "cloudy"),
        ("10", "Chubascos débiles", "rainy"),
        ("12", "Lluvia débil", "rainy"),
        ("30", "Tormenta", "lightning"),
        ("31", "Tormenta con lluvia", "lightning-rainy"),
        ("20", "Nieve débil", "snowy"),
        ("21", "Lluvia y nieve", "snowy-rainy"),
        ("22", "Aguanieve", "snowy-rainy"),
        ("23", "Granizo", "hail"),
        ("24", "Niebla", "fog"),
        ("14", "Lluvia fuerte", "pouring"),
        ("15", "Chubascos intensos", "pouring"),
        ("16", "Viento fuerte", "windy"),
        ("05", "Intervalos nubosos", "partlycloudy"),
        ("06", "Cubierto", "cloudy"),
        ("07", "Soleado", "sunny"),
        ("99", "Algo desconocido", None),
        (None, None, None),
    ],
)
def test_condition(symbol: str | None, description: str | None, expected: str) -> None:
    """Known symbols map directly and others by their description."""
    assert condition_for(symbol, description) == expected


def test_clear_night() -> None:
    """A clear sky at night is reported as a clear night."""
    assert condition_for("00", "Despejado", is_daytime=False) == "clear-night"
    assert condition_for("04", "Muy nuboso", is_daytime=False) == "cloudy"


def test_clear_sky_irradiance() -> None:
    """A clear sky gives more light the higher the sun, and none below it."""
    assert clear_sky_irradiance(-5) == 0
    assert clear_sky_irradiance(0) == 0
    assert round(clear_sky_irradiance(20)) == 318
    assert clear_sky_irradiance(60) > clear_sky_irradiance(20)


@pytest.mark.parametrize(
    ("forecast", "precipitation", "irradiance", "elevation", "expected"),
    [
        # Rain measured by the station wins over a dry forecast.
        ("sunny", 0.2, 300, 20, "rainy"),
        ("clear-night", 0.1, None, None, "rainy"),
        ("fog", 0.1, None, None, "rainy"),
        (None, 0.1, None, None, "rainy"),
        # A forecast that already has rain, snow or storms is kept.
        ("pouring", 0.4, None, None, "pouring"),
        ("lightning-rainy", 0.1, None, None, "lightning-rainy"),
        ("snowy", 0.1, None, None, "snowy"),
        # In daylight the light measured tells how cloudy the sky is.
        ("sunny", 0.0, 61.4, 20.3, "cloudy"),
        ("sunny", None, 150, 20.3, "partlycloudy"),
        ("cloudy", 0.0, 300, 20.3, "sunny"),
        (None, None, 61.4, 20.3, "cloudy"),
        # The light says nothing with a low sun, or about fog or rain.
        ("sunny", 0.0, 10, 5, "sunny"),
        ("fog", 0.0, 300, 20.3, "fog"),
        ("rainy", 0.0, 300, 20.3, "rainy"),
        ("clear-night", 0.0, None, None, "clear-night"),
        ("sunny", None, None, None, "sunny"),
        (None, None, None, None, None),
    ],
)
def test_observed_condition(
    forecast: str | None,
    precipitation: float | None,
    irradiance: float | None,
    elevation: float | None,
    expected: str | None,
) -> None:
    """The forecast condition is corrected with the station readings."""
    assert (
        observed_condition(
            forecast,
            precipitation=precipitation,
            irradiance=irradiance,
            sun_elevation=elevation,
        )
        == expected
    )
