# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-18

### Fixed

- The weather entity's current condition now follows what the station
  measures: rain in the last 30 minutes shows as rainy, and in daylight the
  solar irradiance decides between sunny, partly cloudy and cloudy.
- The radar's coastline, borders and city names are drawn over the rain, so
  they stay visible during heavy rain.
- Forecast locations show their official names, with accents, as on the
  Euskalmet website, and a name shared by two zones is listed once.
- The weather warning binary sensor reads "No warning" and "Warning active"
  instead of "Safe" and "Unsafe", in every language.
- The device no longer shows the station type, in English only, as its model.
- The station list no longer repeats a municipality that is already in the
  station's name, and shows distances in whole kilometres.

## [0.1.0] - 2026-12-11

First release.

### Added

- Configuration from the UI: private API key, station sorted by distance with
  the nearest one sending readings preselected, forecast location and warning
  zone, with suggested defaults. A second station can reuse the stored key.
- Options for the update interval, forecast location and warning zone, and
  reconfiguration to move an entry to another station while keeping its
  entity IDs, history and automations.
- Reauthentication when Euskalmet rejects the key, and a repair issue when a
  station sends no readings for more than 12 hours or is withdrawn.
- Sensors for every measure the station reports (temperature, humidity,
  pressure, solar irradiance, precipitation, wind speed, gust and direction)
  and the time of the latest reading. Stale values become unavailable.
- Dew point and apparent temperature sensors, also shown by the weather entity.
- Today's precipitation total, minimum and maximum temperature and maximum
  wind gust, counted from local midnight, with the time of each extreme.
- Weather entity with the current condition, station values and daily and
  hourly forecasts.
- Weather warning binary sensor with level, causes, description and validity,
  and warning level sensors for today and tomorrow.
- Precipitation radar camera: Euskalmet's latest radar image drawn on a
  basemap, downloaded only while someone is looking at it.
- Coast sensors: wave height and sea temperature with the marine forecast,
  and the next high and low tide at Bilbao or Pasaia. They are enabled by
  default for coastal forecast locations and make no requests while disabled.
- Pollen sensor, disabled by default: the latest daily count published for
  the nearest pollen trap, by species. Counts are published weekly and more
  than a week late.
- Diagnostics with the API key redacted.
- Translations in Spanish, Basque and English.
- No packages to install, and about 12 requests per hour per station, well
  below the API rate limit.

[Unreleased]: https://github.com/elazaroo/ha-euskalmet-opendata/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/elazaroo/ha-euskalmet-opendata/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/elazaroo/ha-euskalmet-opendata/releases/tag/v0.1.0
