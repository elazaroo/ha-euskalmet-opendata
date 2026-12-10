"""Shared fixtures for the Euskalmet (Open Data) tests."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

FIXTURES = Path(__file__).parent / "fixtures"


@cache
def load_fixture(name: str) -> Any:
    """Return a JSON fixture recorded from the API and anonymized."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@cache
def _private_key_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def private_key_pem() -> str:
    """Return a throwaway RSA private key in PEM format."""
    return _private_key_pem()


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components in every test."""
