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
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .api import LOCAL_TZ, POLLEN_STATIONS
from .const import (
    COASTAL_FORECAST_ZONES,
    CONF_ZONE_ID,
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
    POLLEN_ATTRIBUTION,
    STALE_AFTER,
)
from .coordinator import (
    EuskalmetAlertCoordinator,
    EuskalmetCoastCoordinator,
    EuskalmetOnDemandCoordinator,
    EuskalmetPollenCoordinator,
    EuskalmetStationCoordinator,
)
from .entity import EuskalmetEntity
from .meteo import apparent_temperature, dew_point

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from . import EuskalmetConfigEntry
    from .api import Alert, Measurement, SeaForecast, Series, Station, Tide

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


@dataclass(frozen=True, kw_only=True)
class EuskalmetSeaSensorEntityDescription(SensorEntityDescription):
    """A value of the forecast for the coast."""

    value_fn: Callable[[SeaForecast], float | None]
    with_forecast: bool = False


SEA_SENSORS: tuple[EuskalmetSeaSensorEntityDescription, ...] = (
    EuskalmetSeaSensorEntityDescription(
        key="wave_height",
        translation_key="wave_height",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda sea: sea.wave_height,
        with_forecast=True,
    ),
    EuskalmetSeaSensorEntityDescription(
        key="water_temperature",
        translation_key="water_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda sea: sea.water_temperature,
    ),
)

TIDE_SENSORS = (
    SensorEntityDescription(
        key="next_high_tide",
        translation_key="next_high_tide",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    SensorEntityDescription(
        key="next_low_tide",
        translation_key="next_low_tide",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
)

POLLEN = SensorEntityDescription(key="pollen", translation_key="pollen")

LAST_READING = SensorEntityDescription(
    key="last_reading",
    translation_key="last_reading",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EuskalmetConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create a sensor for every measure the station reports and its warnings."""
    data = entry.runtime_data
    coordinator = data.station_coordinator
    measured = coordinator.data.measurements
    # A station that is silent at startup keeps the sensors created before.
    # Otherwise only what it measures is created, so after moving to another
    # station the sensors it lacks are no longer provided and can be removed.
    registered = (
        set()
        if measured
        else {
            registry_entry.unique_id
            for registry_entry in er.async_entries_for_config_entry(
                er.async_get(hass), entry.entry_id
            )
        }
    )

    def wanted(key: str, measures: tuple[str, ...]) -> bool:
        return (
            all(measure in measured for measure in measures)
            or f"{data.station.station_id}_{key}" in registered
        )

    entities: list[SensorEntity] = [
        EuskalmetMeasurementSensor(coordinator, description)
        for description in SENSORS
        if wanted(description.key, (description.measure,))
    ]
    entities.extend(
        EuskalmetDerivedSensor(coordinator, description)
        for description in DERIVED_SENSORS
        if wanted(description.key, description.measures)
    )
    entities.extend(
        EuskalmetDaySensor(coordinator, description)
        for description in DAY_SENSORS
        if wanted(description.key, (description.measure,))
    )
    entities.append(EuskalmetLastReadingSensor(coordinator, LAST_READING))
    entities.extend(
        EuskalmetWarningLevelSensor(data.alert_coordinator, data.station, description)
        for description in WARNING_SENSORS
    )
    coastal = entry.options[CONF_ZONE_ID] in COASTAL_FORECAST_ZONES
    entities.extend(
        EuskalmetSeaSensor(
            data.coast_coordinator, data.station, description, enabled_default=coastal
        )
        for description in SEA_SENSORS
    )
    entities.extend(
        EuskalmetTideSensor(
            data.coast_coordinator, data.station, description, enabled_default=coastal
        )
        for description in TIDE_SENSORS
    )
    entities.append(
        EuskalmetPollenSensor(
            data.pollen_coordinator, data.station, POLLEN, enabled_default=False
        )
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
        value = self.entity_description.value_fn(*values)
        # The inputs have two decimals, so more would only be noise.
        return round(value, 2) if value is not None else None


class EuskalmetDaySensor(EuskalmetStationSensor):
    """The total, minimum or maximum of a measure since local midnight."""

    entity_description: EuskalmetDaySensorEntityDescription
    _unrecorded_attributes = frozenset({"time"})
    _follows_local_day = True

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
    _follows_local_day = True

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


class EuskalmetOnDemandSensor[CoordinatorT: EuskalmetOnDemandCoordinator](
    EuskalmetEntity[CoordinatorT], SensorEntity
):
    """A sensor whose data is only downloaded while it is enabled."""

    def __init__(
        self,
        coordinator: CoordinatorT,
        station: Station,
        description: SensorEntityDescription,
        *,
        enabled_default: bool,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, station, description.key)
        self.entity_description = description
        self._attr_entity_registry_enabled_default = enabled_default

    async def async_added_to_hass(self) -> None:
        """Start downloading the data, which nothing fetches otherwise."""
        await super().async_added_to_hass()
        self.coordinator.async_start()


class EuskalmetSeaSensor(EuskalmetOnDemandSensor[EuskalmetCoastCoordinator]):
    """A value of today's forecast for the Basque coast."""

    entity_description: EuskalmetSeaSensorEntityDescription
    _unrecorded_attributes = frozenset({"forecast", "visibility"})

    def _sea(self) -> SeaForecast | None:
        return self.coordinator.data.sea if self.coordinator.data else None

    @property
    def native_value(self) -> float | None:
        """Return the forecast value."""
        sea = self._sea()
        return self.entity_description.value_fn(sea) if sea else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the forecast text and visibility, in Basque when possible."""
        if not self.entity_description.with_forecast:
            return None
        sea = self._sea()
        if sea is None:
            return {"forecast": None, "visibility": None}
        basque = self.hass.config.language == "eu"
        return {
            "forecast": (sea.description_eu if basque else None) or sea.description,
            "visibility": (sea.visibility_eu if basque else None) or sea.visibility,
        }


class EuskalmetTideSensor(EuskalmetOnDemandSensor[EuskalmetCoastCoordinator]):
    """The time of the next high or low tide at the nearest port."""

    _unsub_passed: CALLBACK_TYPE | None = None

    def _next(self) -> Tide | None:
        if not self.coordinator.data:
            return None
        high = self.entity_description.key == "next_high_tide"
        now = dt_util.utcnow()
        return next(
            (
                tide
                for tide in self.coordinator.data.tides
                if tide.high == high and tide.time > now
            ),
            None,
        )

    async def async_added_to_hass(self) -> None:
        """Wait for the next tide, and stop waiting when the entity is removed."""
        await super().async_added_to_hass()
        self.async_on_remove(self._cancel)
        self._schedule()

    @callback
    def _cancel(self) -> None:
        if self._unsub_passed:
            self._unsub_passed()
            self._unsub_passed = None

    @callback
    def _schedule(self) -> None:
        """Update the state again when the next tide has passed."""
        self._cancel()
        if tide := self._next():
            self._unsub_passed = async_track_point_in_utc_time(
                self.hass, self._tide_passed, tide.time
            )

    @callback
    def _tide_passed(self, _now: datetime) -> None:
        self._unsub_passed = None
        self._schedule()
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._schedule()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the next tide."""
        tide = self._next()
        return tide.time if tide else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the height of the tide and the port it belongs to."""
        tide = self._next()
        return {
            "height": tide.height if tide else None,
            "port": self.coordinator.tide_location.capitalize(),
        }


class EuskalmetPollenSensor(EuskalmetOnDemandSensor[EuskalmetPollenCoordinator]):
    """The latest daily pollen count of the nearest pollen trap."""

    _attr_attribution = POLLEN_ATTRIBUTION
    _unrecorded_attributes = frozenset({"species"})

    @property
    def native_value(self) -> float | None:
        """Return the pollen grains per cubic metre of all species."""
        return self.coordinator.data.total if self.coordinator.data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the day counted, the trap and the count of each species."""
        count = self.coordinator.data
        return {
            "date": count.day.isoformat() if count else None,
            "station": POLLEN_STATIONS[self.coordinator.municipality_id][0],
            "species": count.species if count else {},
        }
