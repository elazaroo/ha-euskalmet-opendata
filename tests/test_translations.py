"""Consistency checks for the translation files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

COMPONENT = Path(__file__).parents[1] / "custom_components" / "euskalmet_opendata"
LANGUAGES = sorted(path.stem for path in (COMPONENT / "translations").glob("*.json"))


def _flatten(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            flat |= _flatten(value, f"{prefix}{key}.")
        else:
            flat[f"{prefix}{key}"] = value
    return flat


def _load(path: Path) -> dict[str, str]:
    return _flatten(json.loads(path.read_text(encoding="utf-8")))


def test_english_matches_strings() -> None:
    """The English translation is the source strings file."""
    assert _load(COMPONENT / "translations" / "en.json") == _load(
        COMPONENT / "strings.json"
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_translation_complete(language: str) -> None:
    """Every language has the same keys and placeholders as the source."""
    source = _load(COMPONENT / "strings.json")
    translation = _load(COMPONENT / "translations" / f"{language}.json")
    assert translation.keys() == source.keys()
    for key, text in source.items():
        assert set(re.findall(r"{\w+}", translation[key])) == set(
            re.findall(r"{\w+}", text)
        ), key


def test_languages() -> None:
    """Spanish, Basque and English are provided."""
    assert LANGUAGES == ["en", "es", "eu"]
