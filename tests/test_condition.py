"""Tests for mapping Euskalmet weather symbols to conditions."""

from __future__ import annotations

import pytest

from custom_components.euskalmet_opendata.condition import condition_for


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
