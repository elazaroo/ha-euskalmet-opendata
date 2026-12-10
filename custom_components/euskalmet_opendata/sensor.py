"""Sensors for the readings of a Euskalmet station."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    EntityCategory,
    UnitOfIrradiance,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.util import dt as dt_util

from .const import STALE_AFTER
from .coordinator import EuskalmetStationCoordinator
from .entity import EuskalmetEntity

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import EuskalmetConfigEntry
    from .api import Measurement

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class EuskalmetSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor for one measure of a station."""

    measure: str
    value_fn: Callable[[float], float] = float


SENSORS: tuple[EuskalmetSensorEntityDescription, ...] = (
    EuskalmetSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        measure="measuresForAir/temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        measure="measuresForAir/humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        # Saturated sensors report slightly above 100 %.
        value_fn=lambda value: min(value, 100.0),
    ),
    EuskalmetSensorEntityDescription(
        key="pressure",
        translation_key="pressure",
        measure="measuresForAtmosphere/pressure",
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="irradiance",
        translation_key="irradiance",
        measure="measuresForSun/irradiance",
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        suggested_display_precision=0,
    ),
    EuskalmetSensorEntityDescription(
        key="precipitation",
        translation_key="precipitation",
        measure="measuresForWater/precipitation",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_speed",
        translation_key="wind_speed",
        measure="measuresForWind/mean_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_gust",
        translation_key="wind_gust",
        measure="measuresForWind/max_speed",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_direction",
        translation_key="wind_direction",
        measure="measuresForWind/mean_direction",
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_speed_deviation",
        translation_key="wind_speed_deviation",
        measure="measuresForWind/speed_sigma",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_direction_deviation",
        translation_key="wind_direction_deviation",
        measure="measuresForWind/direction_sigma",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

LAST_READING = SensorEntityDescription(
    key="last_reading",
    translation_key="last_reading",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EuskalmetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create a sensor for every measure the station reports."""
    coordinator = entry.runtime_data.station_coordinator
    measured = coordinator.data.measurements
    entities: list[SensorEntity] = [
        EuskalmetMeasurementSensor(coordinator, description)
        for description in SENSORS
        if description.measure in measured
    ]
    entities.append(EuskalmetLastReadingSensor(coordinator, LAST_READING))
    async_add_entities(entities)


class EuskalmetStationSensor(
    EuskalmetEntity[EuskalmetStationCoordinator], SensorEntity
):
    """A sensor fed by the readings of a station."""

    def __init__(
        self,
        coordinator: EuskalmetStationCoordinator,
        description: SensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, coordinator.station, description.key)
        self.entity_description = description


class EuskalmetMeasurementSensor(EuskalmetStationSensor):
    """The latest value of one measure."""

    entity_description: EuskalmetSensorEntityDescription

    @property
    def _measurement(self) -> Measurement | None:
        """Return the measurement if it is recent enough to be trusted."""
        measurement = self.coordinator.data.measurements.get(
            self.entity_description.measure
        )
        if measurement is None or dt_util.utcnow() - measurement.time > STALE_AFTER:
            return None
        return measurement

    @property
    def available(self) -> bool:
        """Return whether a recent value is known."""
        return super().available and self._measurement is not None

    @property
    def native_value(self) -> float | None:
        """Return the latest value."""
        if (measurement := self._measurement) is None:
            return None
        return self.entity_description.value_fn(measurement.value)


class EuskalmetLastReadingSensor(EuskalmetStationSensor):
    """The time of the latest reading of the station."""

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the latest reading."""
        return self.coordinator.data.time
