"""Diagnostics for the Euskalmet (Open Data) integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data

from .const import CONF_PRIVATE_KEY

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from . import EuskalmetConfigEntry

TO_REDACT = {CONF_PRIVATE_KEY}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EuskalmetConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry, without the API key."""
    data = entry.runtime_data
    coordinator = data.station_coordinator
    forecast = data.forecast_coordinator
    alerts = data.alert_coordinator
    return {
        "entry": {
            "data": async_redact_data(entry.data, TO_REDACT),
            "options": dict(entry.options),
        },
        "station": asdict(data.station),
        "station_coordinator": {
            "last_update_success": coordinator.last_update_success,
            "update_interval": str(coordinator.update_interval),
            "readings": {
                key: {"value": measurement.value, "time": measurement.time.isoformat()}
                for key, measurement in coordinator.data.measurements.items()
            },
        },
        "forecast_coordinator": {
            "last_update_success": forecast.last_update_success,
            "location": asdict(forecast.location),
            "daily": len(forecast.data.daily),
            "hourly": len(forecast.data.hourly),
        },
        "alert_coordinator": {
            "last_update_success": alerts.last_update_success,
            "zone_id": alerts.zone_id,
            "alerts": [asdict(alert) for alert in alerts.data],
        },
    }
