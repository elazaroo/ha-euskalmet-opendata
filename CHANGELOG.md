# Changelog

All notable changes to this project are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Today's precipitation total, minimum and maximum temperature and maximum
  wind gust, counted from local midnight, with the time of each extreme. They
  are computed from the readings already downloaded.
- Dew point and apparent temperature sensors, also shown by the weather entity.
- Warning level sensors for today and tomorrow.
- Precipitation radar camera: Euskalmet's latest radar image drawn on a
  basemap, downloaded only while someone is looking at it.
- Reconfigure an entry to move it to another station, keeping its entity IDs,
  history and automations.
- A repair issue when a station sends no readings for more than 12 hours.
- Coast sensors: wave height and sea temperature with the marine forecast,
  and the next high and low tide at Bilbao or Pasaia. They are enabled by
  default for coastal forecast locations and make no requests while disabled.
- Pollen sensor, disabled by default: the latest daily count published for
  the nearest pollen trap, by species. Counts are published weekly and more
  than a week late.

### Changed

- The previous day of readings is downloaded once it is complete and kept for
  the day, so the local day can be summarised from midnight.
- Long warning attributes are no longer stored in the recorder database.
- Readings, forecast and warnings are downloaded in parallel at startup.
- The integration no longer installs any package: the Keccak-256 hash of the
  key is computed by the integration itself.
- The API key is loaded outside the event loop.
- The station list preselects the nearest station that is sending readings.
- A station loads even when its forecast or warnings cannot be fetched yet.
- Dew point and apparent temperature are rounded to two decimals.
- The forecast is updated every hour and the coast data every 3 hours, and
  documents issued on earlier days are not downloaded again: about 12 requests
  per hour per station.
- The radar basemap is no longer kept in memory between images.
- The official name of the forecast location is no longer fetched; it was only
  shown in diagnostics.
- Tokens are dated a minute earlier, so a clock running slightly fast is not
  refused.

### Removed

- The development probe script and the sandbox server support.

### Fixed

- The options could not be opened, nor diagnostics downloaded, while the
  entry was waiting to be set up. Diagnostics now include the coast and pollen
  data.
- A single refused request, or any refusal from the pollen service, asked for
  a new key and stopped updates until a reload. The key is now checked first.
- Missing tide tables, empty days of readings and station lists with failed
  requests were kept as if complete instead of being requested again.
- Right after midnight a warning in force disappeared until the day's
  warnings were issued; the previous day's warnings are now used meanwhile.
- Sensors of measures that were missing when Home Assistant started were not
  created until a reload.
- A station without a position or a response in an unknown charset failed the
  setup.
- A single refused request at startup asked for a new key; the key is now
  checked first there too.
- A withdrawn station kept the entry retrying silently; it now raises the
  repair issue that suggests moving the entry to another station.
- Readings of the last hour of the previous day that arrived late were lost
  for today's summaries.
- Between local midnight and 01:00 (02:00 in summer) the hourly forecast
  lacked the current hour.
- Warnings and today's summaries changed day up to 30 minutes after midnight;
  they now change at midnight.
- The next tide was not followed again after the sensor was added again.
- After moving an entry to another station, sensors the new station lacks
  stayed unavailable for good; they can now be removed.
- Starting a second setup of a station being set up showed an untranslated
  message.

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
