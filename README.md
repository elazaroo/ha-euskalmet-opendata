# Euskalmet (Open Data) for Home Assistant

Unofficial Home Assistant integration for the [Euskalmet open data API](https://opendata.euskadi.eus/api-euskalmet/-/api-de-euskalmet/):
weather station readings, forecasts by location and weather warnings for the Basque Country.

> **Status:** under development, not ready for use yet.

This project is not affiliated with, endorsed by or connected to Euskalmet or the Basque Government.

## Development

Probe the API before working on the integration (the output must not be committed):

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_dev.txt
export EUSKALMET_TEST_LAT=43.2630 EUSKALMET_TEST_LON=-2.9350
python scripts/probe.py --sandbox --date 2022-09-26
```

The sandbox server answers without keys but serves old data. For the production
server, export `EUSKALMET_PRIVATE_KEY` and drop `--sandbox`.

## License

Code: [MIT](LICENSE). Data: Euskalmet - Agencia Vasca de Meteorología, through Open Data Euskadi.
