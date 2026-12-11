"""Constants for the Euskalmet (Open Data) integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "euskalmet_opendata"

ATTRIBUTION: Final = "Datos: Euskalmet - Agencia Vasca de Meteorología (CC BY 4.0)"
POLLEN_ATTRIBUTION: Final = (
    "Datos: Departamento de Salud del Gobierno Vasco, a través de Open Data Euskadi"
)
KEY_PORTAL_URL: Final = "https://api.euskadi.eus/met01uiApiKeyUsersWar/index.jsp"

CONF_PRIVATE_KEY: Final = "private_key"
CONF_STATION_ID: Final = "station_id"
CONF_LOCATION: Final = "location"
CONF_ZONE_ID: Final = "zone_id"
CONF_LOCATION_ID: Final = "location_id"
CONF_LOCATION_NAME: Final = "location_name"
CONF_ALERT_ZONE: Final = "alert_zone"
CONF_SCAN_INTERVAL: Final = "scan_interval"

DEFAULT_SCAN_INTERVAL: Final = 10
MIN_SCAN_INTERVAL: Final = 5
MAX_SCAN_INTERVAL: Final = 60
FORECAST_UPDATE_INTERVAL: Final = timedelta(hours=1)
ALERT_UPDATE_INTERVAL: Final = timedelta(minutes=30)
# The sea forecast is issued once a day and tide tables do not change.
COAST_UPDATE_INTERVAL: Final = timedelta(hours=3)
POLLEN_UPDATE_INTERVAL: Final = timedelta(hours=6)
STATION_CACHE_TTL: Final = timedelta(hours=12)

COASTAL_FORECAST_ZONES: Final = frozenset(
    {"coast_zone", "donostialdea", "great_bilbao"}
)
EBRO_FORECAST_ZONE: Final = "ebro_valley"
MAX_BACKOFF: Final = timedelta(hours=1)
STALE_AFTER: Final = timedelta(minutes=90)
NOT_REPORTING_AFTER: Final = timedelta(hours=12)
MANUFACTURER: Final = "Euskalmet"

MEASURE_TEMPERATURE: Final = "measuresForAir/temperature"
MEASURE_HUMIDITY: Final = "measuresForAir/humidity"
MEASURE_PRESSURE: Final = "measuresForAtmosphere/pressure"
MEASURE_IRRADIANCE: Final = "measuresForSun/irradiance"
MEASURE_PRECIPITATION: Final = "measuresForWater/precipitation"
MEASURE_WIND_SPEED: Final = "measuresForWind/mean_speed"
MEASURE_WIND_GUST: Final = "measuresForWind/max_speed"
MEASURE_WIND_DIRECTION: Final = "measuresForWind/mean_direction"
MEASURE_WIND_SPEED_SIGMA: Final = "measuresForWind/speed_sigma"
MEASURE_WIND_DIRECTION_SIGMA: Final = "measuresForWind/direction_sigma"
