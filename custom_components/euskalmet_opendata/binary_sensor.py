"""Weather warning binary sensor for the zone of a station."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.util import dt as dt_util

from .api import LOCAL_TZ
from .coordinator import EuskalmetAlertCoordinator
from .entity import EuskalmetEntity

if TYPE_CHECKING:
    from datetime import date

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import EuskalmetConfigEntry
    from .api import Alert, Station

PARALLEL_UPDATES = 0

# No device class: the safety class would show "Safe" and "Unsafe", while
# the translations name the states after the warning itself.
WARNING = BinarySensorEntityDescription(key="warning", translation_key="warning")


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EuskalmetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the weather warning sensor of a station."""
    data = entry.runtime_data
    async_add_entities(
        [EuskalmetWarningSensor(data.alert_coordinator, data.station, WARNING)]
    )


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time(), LOCAL_TZ)


class EuskalmetWarningSensor(
    EuskalmetEntity[EuskalmetAlertCoordinator], BinarySensorEntity
):
    """On while a yellow, orange or red warning applies today."""

    # Long texts that would only bloat the recorder database.
    _unrecorded_attributes = frozenset({"description", "upcoming"})
    _follows_local_day = True

    def __init__(
        self,
        coordinator: EuskalmetAlertCoordinator,
        station: Station,
        description: BinarySensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, station, description.key)
        self.entity_description = description

    def _description(self, alert: Alert) -> str | None:
        """Return the warning texts in Basque or Spanish, as configured."""
        basque = self.hass.config.language == "eu"
        texts = [
            (item.description_eu if basque else None) or item.description
            for item in alert.items
        ]
        return "\n".join(text for text in texts if text) or None

    def _today(self) -> Alert | None:
        today = dt_util.now(LOCAL_TZ).date()
        return next(
            (alert for alert in self.coordinator.data if alert.day == today), None
        )

    @property
    def is_on(self) -> bool:
        """Return whether a warning applies today."""
        alert = self._today()
        return alert is not None and alert.is_active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the level, causes, text and validity of the warnings."""
        today = dt_util.now(LOCAL_TZ).date()
        attributes: dict[str, Any] = {
            "zone": self.coordinator.zone_id.lower(),
            "level": None,
            "causes": [],
            "description": None,
            "valid_from": None,
            "valid_until": None,
            "issued": None,
        }
        if (alert := self._today()) is not None:
            attributes |= {
                "level": alert.severity.lower() or None,
                "causes": [item.cause for item in alert.items],
                "description": self._description(alert),
                "valid_from": _start_of(alert.day).isoformat(),
                "valid_until": _start_of(alert.day + timedelta(days=1)).isoformat(),
                "issued": alert.issued.isoformat() if alert.issued else None,
            }
        attributes["upcoming"] = [
            {
                "date": alert.day.isoformat(),
                "level": alert.severity.lower(),
                "causes": [item.cause for item in alert.items],
                "description": self._description(alert),
            }
            for alert in self.coordinator.data
            if alert.day > today and alert.is_active
        ]
        return attributes
