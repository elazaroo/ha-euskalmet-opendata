<p align="center">
  <img src="https://raw.githubusercontent.com/elazaroo/ha-euskalmet-opendata/main/custom_components/euskalmet_opendata/brand/icon@2x.png" alt="" width="112">
</p>

<h1 align="center">Euskalmet (Open Data)</h1>

<p align="center">
  Weather station readings, forecasts, warnings and radar for the Basque Country,<br>
  from the <a href="https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/">Euskalmet open data API</a>.
</p>

<p align="center">
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/releases/latest"><img src="https://img.shields.io/github/v/release/elazaroo/ha-euskalmet-opendata?style=flat-square" alt="Release"></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=flat-square" alt="HACS"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white" alt="Home Assistant 2026.10+">
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/elazaroo/ha-euskalmet-opendata/validate.yml?branch=main&style=flat-square&label=validate" alt="Validate"></a>
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/elazaroo/ha-euskalmet-opendata/tests.yml?branch=main&style=flat-square&label=tests" alt="Tests"></a>
  <a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/LICENSE"><img src="https://img.shields.io/github/license/elazaroo/ha-euskalmet-opendata?style=flat-square" alt="License"></a>
</p>

<p align="center"><b>English</b> · <a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/README.es.md">Español</a> · <a href="https://github.com/elazaroo/ha-euskalmet-opendata/blob/main/README.eu.md">Euskara</a></p>

> This project is not affiliated with, endorsed by or connected to Euskalmet or the Basque Government.

## Highlights

- **Station readings every 10 minutes**, and a stale value shows as *unavailable*, never as 0.
- **Today's summary**: rain total, minimum, maximum and strongest gust since midnight, computed from the readings without extra requests.
- **Daily and hourly forecast** and **weather warnings** for your zone.
- **Precipitation radar** that is only downloaded while you look at it.
- Optional **coast** (waves, sea temperature, tides) and **pollen** sensors.
- **Lightweight**: nothing to install and about 12 requests per hour per station.
- In **English, Spanish and Basque**.

<p align="center">
  <img src="https://raw.githubusercontent.com/elazaroo/ha-euskalmet-opendata/main/docs/images/radar.png" alt="Euskalmet precipitation radar camera" width="480"><br>
  <sub>The precipitation radar camera. Data: Euskalmet (CC BY 4.0); basemap: Natural Earth.</sub>
</p>

## Features

Each configured station is a device with:

| Entity | Description |
|---|---|
| Sensors | One per measure the station reports: temperature, humidity, pressure, solar irradiance, precipitation in the last 10 minutes, wind speed, gust and direction. Wind deviation sensors are disabled by default. |
| Today's summary | Precipitation total, minimum and maximum temperature and maximum wind gust since local midnight, with the time of each extreme. |
| Derived | Dew point and apparent temperature, computed from temperature, humidity and wind. |
| Last reading | Time of the latest reading (diagnostic). |
| `weather` | Current condition from the forecast, corrected with the rain and sunlight measured by the station; values measured by the station; daily and hourly forecasts. |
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

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=elazaroo&repository=ha-euskalmet-opendata&category=integration)

1. In HACS, open the ⋮ menu → **Custom repositories**.
2. Add `https://github.com/elazaroo/ha-euskalmet-opendata` with the **Integration** type.
3. Search for **Euskalmet (Open Data)**, download it and restart Home Assistant.

### Manual

Copy `custom_components/euskalmet_opendata` into the `custom_components` folder of your configuration and restart Home Assistant.

## Configuration

[![Add the Euskalmet (Open Data) integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=euskalmet_opendata)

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
- The API allows 400 requests every 2 minutes per key, with no daily limit. A station makes about 12 requests per hour: readings every 10 minutes (configurable), the forecast every hour, warnings every 30 minutes and, if enabled, coast data every 3 hours and pollen every 6 hours. The initial station list (about 150 requests) is cached for 12 hours.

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

Report bugs and ideas in the [issues](https://github.com/elazaroo/ha-euskalmet-opendata/issues).
