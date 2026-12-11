# Euskalmet (Open Data) for Home Assistant

[Español](README.md) · [Euskara](README.eu.md) · **English**

Unofficial Home Assistant integration for the [Euskalmet open data API](https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/): weather station readings every 10 minutes, forecasts by location and weather warnings for the Basque Country.

> This project is not affiliated with, endorsed by or connected to Euskalmet or the Basque Government.

## Features

Each configured station is a device with:

| Entity | Description |
|---|---|
| Sensors | One per measure the station reports: temperature, humidity, pressure, solar irradiance, precipitation in the last 10 minutes, wind speed, gust and direction. Wind deviation sensors are disabled by default. |
| Today's summary | Precipitation total, minimum and maximum temperature and maximum wind gust since local midnight, with the time of each extreme. |
| Derived | Dew point and apparent temperature, computed from temperature, humidity and wind. |
| Last reading | Time of the latest reading (diagnostic). |
| `weather` | Current condition from the forecast, values measured by the station, and daily and hourly forecasts. |
| Weather warning | Binary sensor that is on while a yellow, orange or red warning applies today in the chosen zone. |
| Warning level | Level for today and tomorrow: `none`, `yellow`, `orange` or `red`. |
| Coast | Wave height and sea temperature (with the marine forecast text and visibility), and the next high and low tide at the nearest port with a tide table, with their height. Enabled by default only when the forecast location is on the coast; otherwise you can enable them. Disabled, they make no requests. |
| Pollen | Disabled by default. Pollen grains per m³ on the latest published day at the nearest pollen trap (Bilbao, Vitoria-Gasteiz or Donostia), with the date and the count of each species. Disabled, it makes no requests. |
| Precipitation radar | Camera with Euskalmet's latest radar image (every 10 minutes, 100 km around Kapildui) on a map. It is only downloaded when someone looks at it. |

Every entity carries the attribution *Datos: Euskalmet - Agencia Vasca de Meteorología (CC BY 4.0)*.

## Requirements

- Home Assistant 2026.10 or later.
- A Euskalmet API key (free).

## Getting a key

1. Open the [Euskalmet API page](https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/) on Open Data Euskadi and follow its link to the key request portal (`api.euskadi.eus/met01uiApiKeyUsersWar`).
2. Register and request access. You will receive a key pair: the integration only needs the **private key**.
3. Keep it somewhere safe. You can paste it with or without the `BEGIN`/`END` lines, even if the line breaks are lost.

Home Assistant stores the key in its configuration, and the integration never writes it to the logs or diagnostics.

## Installation

### With HACS

1. In HACS, open the ⋮ menu → **Custom repositories**.
2. Add `https://github.com/elazaroo/ha-euskalmet-opendata` with the **Integration** type.
3. Search for **Euskalmet (Open Data)**, download it and restart Home Assistant.

### Manual

Copy `custom_components/euskalmet_opendata` into the `custom_components` folder of your configuration and restart Home Assistant.

## Configuration

**Settings → Devices & services → Add integration → Euskalmet (Open Data)**:

1. **Key**: paste the private key. When adding more stations you can leave it empty to reuse the stored one.
2. **Station**: weather stations sorted by distance to your Home Assistant location (name, municipality and distance). Only stations with readings in the last day are accepted.
3. **Forecast and warnings**: forecast location and warning zone. Both are suggested from the station's municipality and province; check them.

Each station is a separate entry; repeat the process to add more.

**Options** (the entry's *Configure* button): update interval (5-60 minutes, default 10), forecast location and warning zone.

**Changing station** (*Reconfigure* in the entry's menu): pick another station and, again, the forecast location and warning zone. Entity IDs, history and automations are kept; only the device name changes.

If a station sends no readings for more than 12 hours, a notice in **Settings → Repairs** suggests changing it. It goes away by itself when data comes back.

If Euskalmet rejects the key, Home Assistant asks for a new one and applies it to every station that used the old one.

## Entities

Entity ids depend on the Home Assistant language. For the *Zorrotza* station in English:

- `sensor.zorrotza_temperature`, `sensor.zorrotza_humidity`, `sensor.zorrotza_pressure`, `sensor.zorrotza_wind_speed`…
- `weather.zorrotza`
- `binary_sensor.zorrotza_weather_warning`
- `camera.zorrotza_precipitation_radar`

A value older than 90 minutes, or a measure the station stops sending, is shown as **unavailable**, never as 0.

### Weather warning attributes

| Attribute | Content |
|---|---|
| `zone` | Warning zone, e.g. `bizkaia_coast` |
| `level` | `green`, `yellow`, `orange` or `red` |
| `causes` | Euskalmet cause codes, e.g. `SEA_COAST_RISK_GALE` |
| `description` | Warning text, in Basque when Home Assistant uses Basque and in Spanish otherwise |
| `valid_from`, `valid_until` | Day the warning applies to (specific hours, when given, are in the text) |
| `issued` | Issue time |
| `upcoming` | Warnings already issued for the next days |

## Examples

### Forecast card

```yaml
type: weather-forecast
entity: weather.zorrotza
forecast_type: hourly
```

### Radar

```yaml
type: picture-entity
entity: camera.zorrotza_precipitation_radar
show_state: false
```

The `time` attribute is the start of the 10 minutes shown by the image.

### Card shown only during a warning

```yaml
type: conditional
conditions:
  - condition: state
    entity: binary_sensor.zorrotza_weather_warning
    state: "on"
card:
  type: markdown
  content: >-
    **Warning: {{ state_attr('binary_sensor.zorrotza_weather_warning', 'level') }}**

    {{ state_attr('binary_sensor.zorrotza_weather_warning', 'description') }}
```

### Notification when a warning starts

```yaml
alias: Euskalmet warning
triggers:
  - trigger: state
    entity_id: binary_sensor.zorrotza_weather_warning
    to: "on"
actions:
  - action: notify.notify
    data:
      title: "Warning: {{ state_attr(trigger.entity_id, 'level') }}"
      message: "{{ state_attr(trigger.entity_id, 'description') }}"
```

## Limitations

- Euskalmet publishes readings about 10-15 minutes late.
- Today's summary is computed from the station readings: if the station stops sending data for a while, the total can fall short.
- Some listed stations send no data or do not measure every quantity.
- Euskalmet does not publish a complete weather symbol table: known symbols map directly and the rest are classified from their description. A symbol without a clear match leaves the state unknown.
- Warning texts exist only in Spanish and Basque.
- The marine forecast covers the whole Basque coast, and Euskalmet only publishes tide tables for Bilbao and Pasaia.
- The Health Department publishes pollen counts once a week and more than a week late: the sensor shows the latest day available, not today. Always check the `date` attribute.
- Euskalmet publishes each radar image about 20 minutes late.
- The API allows 400 requests every 2 minutes per key. A station uses a few requests every 10 minutes; the initial station list (about 150 requests) is cached for 12 hours.

## License and data

- Code: [MIT](LICENSE).
- Data: Euskalmet - Agencia Vasca de Meteorología, through Open Data Euskadi, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit the source if you reuse it.
- Pollen: Basque Government Health Department, through Open Data Euskadi.
- Radar basemap: [Natural Earth](https://www.naturalearthdata.com/) (public domain).

## Development

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
pre-commit install
pytest
```

`scripts/probe.py` queries the API to check its responses (its output must not be committed):

```bash
export EUSKALMET_TEST_LAT=43.2630 EUSKALMET_TEST_LON=-2.9350
python scripts/probe.py --sandbox --date 2022-09-26
```

The sandbox server answers without a key but serves old data. For production, export `EUSKALMET_PRIVATE_KEY` and drop `--sandbox`.

Report bugs and ideas in the [issues](https://github.com/elazaroo/ha-euskalmet-opendata/issues).
