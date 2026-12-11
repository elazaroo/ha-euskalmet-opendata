"""Tests for the quantities derived from station readings."""

from __future__ import annotations

import pytest

from custom_components.euskalmet_opendata.meteo import apparent_temperature, dew_point


def test_dew_point() -> None:
    """The dew point follows the Magnus formula and saturates at 100 %."""
    assert dew_point(20.0, 50.0) == pytest.approx(9.26, abs=0.01)
    assert dew_point(8.39, 101.0) == pytest.approx(8.39)
    assert dew_point(5.0, 0.0) is None


def test_apparent_temperature() -> None:
    """Wind cools and humidity warms the apparent temperature."""
    assert apparent_temperature(25.0, 60.0, 2.0) == pytest.approx(25.85, abs=0.01)
    assert apparent_temperature(25.0, 60.0, 6.0) < apparent_temperature(25.0, 60.0, 2.0)
