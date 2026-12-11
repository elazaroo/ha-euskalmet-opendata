"""Sensors for the readings and the weather warnings of a Euskalmet station."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Any, Literal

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

from .api import LOCAL_TZ
from .const import (
    MEASURE_HUMIDITY,
    MEASURE_IRRADIANCE,
    MEASURE_PRECIPITATION,
    MEASURE_PRESSURE,
    MEASURE_TEMPERATURE,
    MEASURE_WIND_DIRECTION,
    MEASURE_WIND_DIRECTION_SIGMA,
    MEASURE_WIND_GUST,
    MEASURE_WIND_SPEED,
    MEASURE_WIND_SPEED_SIGMA,
    STALE_AFTER,
)
from .coordinator import EuskalmetAlertCoordinator, EuskalmetStationCoordinator
from .entity import EuskalmetEntity
from .meteo import apparent_temperature, dew_point

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import EuskalmetConfigEntry
    from .api import Alert, Measurement, Series, Station

PARALLEL_UPDATES = 0

WARNING_LEVELS = ["none", "yellow", "orange", "red"]


@dataclass(frozen=True, kw_only=True)
class EuskalmetSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor for one measure of a station."""

    measure: str
    value_fn: Callable[[float], float] = float


@dataclass(frozen=True, kw_only=True)
class EuskalmetDerivedSensorEntityDescription(SensorEntityDescription):
    """Describes a sensor computed from several measures of a station."""

    measures: tuple[str, ...]
    value_fn: Callable[..., float | None]


@dataclass(frozen=True, kw_only=True)
class EuskalmetDaySensorEntityDescription(SensorEntityDescription):
    """Describes a summary of one measure since local midnight."""

    measure: str
    statistic: Literal["total", "min", "max"]


@dataclass(frozen=True, kw_only=True)
class EuskalmetWarningSensorEntityDescription(SensorEntityDescription):
    """Describes the warning level of a day."""

    days_ahead: int


SENSORS: tuple[EuskalmetSensorEntityDescription, ...] = (
    EuskalmetSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        measure=MEASURE_TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        measure=MEASURE_HUMIDITY,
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
        measure=MEASURE_PRESSURE,
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPressure.HPA,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="irradiance",
        translation_key="irradiance",
        measure=MEASURE_IRRADIANCE,
        device_class=SensorDeviceClass.IRRADIANCE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfIrradiance.WATTS_PER_SQUARE_METER,
        suggested_display_precision=0,
    ),
    EuskalmetSensorEntityDescription(
        key="precipitation",
        translation_key="precipitation",
        measure=MEASURE_PRECIPITATION,
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_speed",
        translation_key="wind_speed",
        measure=MEASURE_WIND_SPEED,
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_gust",
        translation_key="wind_gust",
        measure=MEASURE_WIND_GUST,
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_direction",
        translation_key="wind_direction",
        measure=MEASURE_WIND_DIRECTION,
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_speed_deviation",
        translation_key="wind_speed_deviation",
        measure=MEASURE_WIND_SPEED_SIGMA,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    EuskalmetSensorEntityDescription(
        key="wind_direction_deviation",
        translation_key="wind_direction_deviation",
        measure=MEASURE_WIND_DIRECTION_SIGMA,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=DEGREE,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

DERIVED_SENSORS: tuple[EuskalmetDerivedSensorEntityDescription, ...] = (
    EuskalmetDerivedSensorEntityDescription(
        key="dew_point",
        translation_key="dew_point",
        measures=(MEASURE_TEMPERATURE, MEASURE_HUMIDITY),
        value_fn=dew_point,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    ),
    EuskalmetDerivedSensorEntityDescription(
        key="apparent_temperature",
        translation_key="apparent_temperature",
        measures=(MEASURE_TEMPERATURE, MEASURE_HUMIDITY, MEASURE_WIND_SPEED),
        value_fn=apparent_temperature,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    ),
)

DAY_SENSORS: tuple[EuskalmetDaySensorEntityDescription, ...] = (
    EuskalmetDaySensorEntityDescription(
        key="precipitation_today",
        translation_key="precipitation_today",
        measure=MEASURE_PRECIPITATION,
        statistic="total",
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        suggested_display_precision=1,
    ),
    EuskalmetDaySensorEntityDescription(
        key="temperature_min_today",
        translation_key="temperature_min_today",
        measure=MEASURE_TEMPERATURE,
        statistic="min",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    ),
    EuskalmetDaySensorEntityDescription(
        key="temperature_max_today",
        translation_key="temperature_max_today",
        measure=MEASURE_TEMPERATURE,
        statistic="max",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
    ),
    EuskalmetDaySensorEntityDescription(
        key="wind_gust_max_today",
        translation_key="wind_gust_max_today",
        measure=MEASURE_WIND_GUST,
        statistic="max",
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
        suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        suggested_display_precision=1,
    ),
)

WARNING_SENSORS: tuple[EuskalmetWarningSensorEntityDescription, ...] = (
    EuskalmetWarningSensorEntityDescription(
        key="warning_level",
        translation_key="warning_level",
        days_ahead=0,
        device_class=SensorDeviceClass.ENUM,
        options=WARNING_LEVELS,
    ),
    EuskalmetWarningSensorEntityDescription(
        key="warning_level_tomorrow",
        translation_key="warning_level_tomorrow",
        days_ahead=1,
        device_class=SensorDeviceClass.ENUM,
        options=WARNING_LEVELS,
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
    """Create a sensor for every measure the station reports and its warnings."""
    data = entry.runtime_data
    coordinator = data.station_coordinator
    measured = coordinator.data.measurements
    entities: list[SensorEntity] = [
        EuskalmetMeasurementSensor(coordinator, description)
        for description in SENSORS
        if description.measure in measured
    ]
    entities.extend(
        EuskalmetDerivedSensor(coordinator, description)
        for description in DERIVED_SENSORS
        if all(measure in measured for measure in description.measures)
    )
    entities.extend(
        EuskalmetDaySensor(coordinator, description)
        for description in DAY_SENSORS
        if description.measure in measured
    )
    entities.append(EuskalmetLastReadingSensor(coordinator, LAST_READING))
    entities.extend(
        EuskalmetWarningLevelSensor(data.alert_coordinator, data.station, description)
        for description in WARNING_SENSORS
    )
    async_add_entities(entities)


def _local_midnight() -> datetime:
    return datetime.combine(dt_util.now(LOCAL_TZ).date(), time(), LOCAL_TZ)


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

    def _fresh(self, measure: str) -> Measurement | None:
        """Return the latest value of a measure if it can still be trusted."""
        measurement = self.coordinator.data.measurements.get(measure)
        if measurement is None or dt_util.utcnow() - measurement.time > STALE_AFTER:
            return None
        return measurement


class EuskalmetMeasurementSensor(EuskalmetStationSensor):
    """The latest value of one measure."""

    entity_description: EuskalmetSensorEntityDescription

    @property
    def available(self) -> bool:
        """Return whether a recent value is known."""
        return (
            super().available
            and self._fresh(self.entity_description.measure) is not None
        )

    @property
    def native_value(self) -> float | None:
        """Return the latest value."""
        if (measurement := self._fresh(self.entity_description.measure)) is None:
            return None
        return self.entity_description.value_fn(measurement.value)


class EuskalmetDerivedSensor(EuskalmetStationSensor):
    """A value computed from the latest values of several measures."""

    entity_description: EuskalmetDerivedSensorEntityDescription

    def _inputs(self) -> list[float] | None:
        values = []
        for measure in self.entity_description.measures:
            if (measurement := self._fresh(measure)) is None:
                return None
            values.append(measurement.value)
        return values

    @property
    def available(self) -> bool:
        """Return whether every input is recent."""
        return super().available and self._inputs() is not None

    @property
    def native_value(self) -> float | None:
        """Return the computed value."""
        if (values := self._inputs()) is None:
            return None
        return self.entity_description.value_fn(*values)


class EuskalmetDaySensor(EuskalmetStationSensor):
    """The total, minimum or maximum of a measure since local midnight."""

    entity_description: EuskalmetDaySensorEntityDescription
    _unrecorded_attributes = frozenset({"time"})

    def _points(self) -> Series:
        return self.coordinator.data.since(
            self.entity_description.measure, _local_midnight()
        )

    def _extreme(self) -> tuple[datetime, float] | None:
        """Return the latest point holding the minimum or maximum value."""
        if not (points := self._points()):
            return None
        pick = min if self.entity_description.statistic == "min" else max
        return pick(reversed(points), key=lambda point: point[1])

    @property
    def available(self) -> bool:
        """Return whether the station is still reporting the measure."""
        return (
            super().available
            and self._fresh(self.entity_description.measure) is not None
        )

    @property
    def native_value(self) -> float | None:
        """Return the summary of today's values."""
        if self.entity_description.statistic == "total":
            return round(sum(value for _, value in self._points()), 2)
        extreme = self._extreme()
        return extreme[1] if extreme else None

    @property
    def last_reset(self) -> datetime | None:
        """Return local midnight for the daily total."""
        if self.entity_description.statistic == "total":
            return _local_midnight()
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return when the minimum or maximum was measured."""
        if self.entity_description.statistic == "total":
            return None
        extreme = self._extreme()
        return {"time": extreme[0].isoformat() if extreme else None}


class EuskalmetLastReadingSensor(EuskalmetStationSensor):
    """The time of the latest reading of the station."""

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the latest reading."""
        return self.coordinator.data.time


class EuskalmetWarningLevelSensor(
    EuskalmetEntity[EuskalmetAlertCoordinator], SensorEntity
):
    """The highest warning level of a day in the zone of the station."""

    entity_description: EuskalmetWarningSensorEntityDescription

    def __init__(
        self,
        coordinator: EuskalmetAlertCoordinator,
        station: Station,
        description: EuskalmetWarningSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, station, description.key)
        self.entity_description = description

    def _alert(self) -> Alert | None:
        day = dt_util.now(LOCAL_TZ).date() + timedelta(
            days=self.entity_description.days_ahead
        )
        return next(
            (alert for alert in self.coordinator.data if alert.day == day), None
        )

    @property
    def native_value(self) -> str | None:
        """Return the warning level, or none when no warning applies."""
        alert = self._alert()
        if alert is None or not alert.is_active:
            return "none"
        level = alert.severity.lower()
        return level if level in WARNING_LEVELS else None
