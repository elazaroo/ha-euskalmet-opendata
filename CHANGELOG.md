# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project follows [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-10

First release.

### Added

- Configuration from the UI: private API key, station sorted by distance,
  forecast location and warning zone, with suggested defaults.
- Options for the update interval, forecast location and warning zone.
- Reauthentication when Euskalmet rejects the key.
- Sensors for every measure the station reports (temperature, humidity,
  pressure, solar irradiance, precipitation, wind speed, gust and direction)
  and the time of the latest reading. Stale values become unavailable.
- Weather entity with the current condition, station values and daily and
  hourly forecasts.
- Weather warning binary sensor with level, causes, description and validity.
- Diagnostics with the API key redacted.
- Translations in Spanish, Basque and English.

[0.1.0]: https://github.com/elazaroo/ha-euskalmet-opendata/releases/tag/v0.1.0
