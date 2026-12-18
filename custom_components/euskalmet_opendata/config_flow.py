"""Config flow for the Euskalmet (Open Data) integration."""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util
from homeassistant.util.location import distance

from . import async_create_client
from .api import (
    ALERT_ZONES,
    STATION_TYPE_METEOROLOGICAL,
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetError,
    EuskalmetInvalidKeyError,
    Location,
    Station,
)
from .const import (
    COASTAL_FORECAST_ZONES,
    CONF_ALERT_ZONE,
    CONF_LOCATION,
    CONF_LOCATION_ID,
    CONF_PRIVATE_KEY,
    CONF_SCAN_INTERVAL,
    CONF_STATION_ID,
    CONF_ZONE_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    EBRO_FORECAST_ZONE,
    KEY_PORTAL_URL,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    STATION_CACHE_TTL,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from . import EuskalmetConfigEntry

_LOGGER = logging.getLogger(__name__)

RECENT_READINGS: timedelta = timedelta(days=1)
# Nearest stations checked for recent readings to pick the preselected one.
DEFAULT_CANDIDATES = 3
_STATIONS_CACHE = "stations"

KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
ALERT_ZONE_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[zone.lower() for zone in ALERT_ZONES],
        mode=SelectSelectorMode.DROPDOWN,
        translation_key=CONF_ALERT_ZONE,
    )
)
SCAN_INTERVAL_SELECTOR = NumberSelector(
    NumberSelectorConfig(
        min=MIN_SCAN_INTERVAL,
        max=MAX_SCAN_INTERVAL,
        step=1,
        mode=NumberSelectorMode.BOX,
        unit_of_measurement="min",
    )
)


def _normalize(text: str) -> str:
    """Return a lowercase ASCII version of a name, without punctuation."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).strip()


def station_label(station: Station, distance: float) -> str:
    """Return a station's name, its municipality and its distance in km."""
    label = station.name
    municipality = station.municipality
    # Names such as "Almike (Bermeo)" already include the municipality.
    if municipality and f" {_normalize(municipality)} " not in (
        f" {_normalize(station.name)} "
    ):
        label = f"{label} ({municipality})"
    return f"{label} · {round(distance)} km"


def suggest_location(municipality: str | None, locations: list[Location]) -> str | None:
    """Return the forecast location that matches a municipality, if any."""
    if not municipality:
        return None
    target = _normalize(municipality)
    words = set(target.split())
    by_name = {_normalize(location.location_id): location for location in locations}
    match = by_name.get(target) or next(
        (location for name, location in by_name.items() if name in words), None
    )
    return _location_value(match) if match else None


def suggest_alert_zone(province: str | None, forecast_zone: str | None) -> str | None:
    """Return a likely warning zone for a station; the user must confirm it."""
    words = set(_normalize(province or "").split())
    coastal = forecast_zone in COASTAL_FORECAST_ZONES
    if words & {"bizkaia", "vizcaya"}:
        return "BIZKAIA_COAST" if coastal else "BIZKAIA_INTERIOR"
    if words & {"gipuzkoa", "guipuzcoa"}:
        return "GIPUZKOA_COAST" if coastal else "GIPUZKOA_INTERIOR"
    if words & {"araba", "alava"}:
        return "CORE" if forecast_zone == EBRO_FORECAST_ZONE else "TRANSITION"
    return None


def _location_value(location: Location) -> str:
    return f"{location.zone_id}/{location.location_id}"


def _location_selector(
    locations: list[Location], keep: str | None = None
) -> SelectSelector:
    """Return a selector of the locations, each name only once.

    A few towns are listed in two forecast zones. Only the first is offered,
    unless the other is the one to keep, because it is already chosen.
    """
    options: dict[str, SelectOptionDict] = {}
    for location in sorted(locations, key=lambda loc: _normalize(loc.display_name)):
        value = _location_value(location)
        name = location.display_name
        if name not in options or value == keep:
            options[name] = SelectOptionDict(value=value, label=name)
    return SelectSelector(
        SelectSelectorConfig(
            options=list(options.values()), mode=SelectSelectorMode.DROPDOWN
        )
    )


def _location_options(value: str) -> dict[str, str]:
    """Return the options that store a forecast location."""
    zone_id, location_id = value.split("/", 1)
    return {CONF_ZONE_ID: zone_id, CONF_LOCATION_ID: location_id}


async def _async_get_stations(
    hass: HomeAssistant, client: EuskalmetClient
) -> list[Station]:
    """Return all stations, cached because listing them costs ~150 requests."""
    cache: dict[str, tuple[datetime, list[Station]]] = hass.data.setdefault(DOMAIN, {})
    if (cached := cache.get(_STATIONS_CACHE)) and (
        dt_util.utcnow() - cached[0] < STATION_CACHE_TTL
    ):
        return cached[1]
    stations = await client.async_get_stations()
    if stations:
        cache[_STATIONS_CACHE] = (dt_util.utcnow(), stations)
    return stations


async def _async_move_station(
    hass: HomeAssistant, entry: ConfigEntry, old_id: str, new_id: str
) -> None:
    """Point the device and entities of an entry at another station.

    Entity ids, history and automations are kept.
    """

    @callback
    def _migrate(entity: er.RegistryEntry) -> dict[str, Any]:
        return {"new_unique_id": new_id + entity.unique_id.removeprefix(old_id)}

    await er.async_migrate_entries(hass, entry.entry_id, _migrate)
    device_registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
        if (DOMAIN, old_id) in device.identifiers:
            device_registry.async_update_device(
                device.id, new_identifiers={(DOMAIN, new_id)}
            )


def _error_key(err: EuskalmetError) -> str:
    """Map a client exception to a flow error key."""
    if isinstance(err, EuskalmetInvalidKeyError):
        return "invalid_key"
    if isinstance(err, EuskalmetAuthenticationError):
        return "invalid_auth"
    return "cannot_connect"


class EuskalmetConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Euskalmet (Open Data)."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._private_key: str | None = None
        self._client: EuskalmetClient | None = None
        self._stations: dict[str, Station] = {}
        self._distances: dict[str, float] = {}
        self._station: Station | None = None
        self._default_station: str | None = None
        self._locations: list[Location] = []

    async def _async_validate_key(self, private_key: str) -> str | None:
        """Validate a key against the API and keep a client on success."""
        try:
            client = await async_create_client(self.hass, private_key)
            await client.async_validate()
        except EuskalmetError as err:
            return _error_key(err)
        except Exception:
            _LOGGER.exception("Unexpected error validating the Euskalmet API key")
            return "unknown"
        self._private_key = private_key
        self._client = client
        return None

    @property
    def _api(self) -> EuskalmetClient:
        """Return the client created when the key was validated."""
        if self._client is None:
            msg = "The API key has not been validated"
            raise RuntimeError(msg)
        return self._client

    def _configured_key(self) -> str | None:
        """Return the key of an existing entry, to reuse it for a new station."""
        for entry in self._async_current_entries(include_ignore=False):
            if key := entry.data.get(CONF_PRIVATE_KEY):
                return key
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the API private key."""
        errors: dict[str, str] = {}
        configured_key = self._configured_key()
        if user_input is not None:
            private_key = user_input.get(CONF_PRIVATE_KEY, "").strip()
            private_key = private_key or configured_key or ""
            if error := await self._async_validate_key(private_key):
                errors["base"] = error
            else:
                return await self.async_step_station()

        key_field = vol.Optional if configured_key else vol.Required
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({key_field(CONF_PRIVATE_KEY): KEY_SELECTOR}),
            errors=errors,
            description_placeholders={"url": KEY_PORTAL_URL},
        )

    async def async_step_station(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick a station, sorted by distance to Home Assistant."""
        errors: dict[str, str] = {}
        if not self._stations:
            try:
                stations = await _async_get_stations(self.hass, self._api)
            except EuskalmetError as err:
                return self.async_abort(reason=_error_key(err))
            configured = {entry.unique_id for entry in self._async_current_entries()}
            for station in stations:
                if (
                    station.station_type == STATION_TYPE_METEOROLOGICAL
                    and station.station_id not in configured
                    and (distance_km := self._distance(station)) is not None
                ):
                    self._stations[station.station_id] = station
                    self._distances[station.station_id] = distance_km
            if not self._stations:
                return self.async_abort(reason="no_stations")

        if user_input is not None:
            station = self._stations[user_input[CONF_STATION_ID]]
            await self.async_set_unique_id(station.station_id)
            self._abort_if_unique_id_configured()
            try:
                reporting = await self._async_is_reporting(station.station_id)
            except EuskalmetError as err:
                errors["base"] = _error_key(err)
            else:
                if reporting:
                    self._station = station
                    return await self.async_step_location()
                errors["base"] = "no_recent_readings"

        nearest = sorted(self._stations.values(), key=self._station_distance)
        if self._default_station is None:
            self._default_station = await self._async_first_reporting(nearest)
        options = [
            SelectOptionDict(
                value=station.station_id,
                label=station_label(station, self._distances[station.station_id]),
            )
            for station in nearest
        ]
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_STATION_ID, default=self._default_station
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=options, mode=SelectSelectorMode.DROPDOWN
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="station", data_schema=schema, errors=errors
        )

    async def _async_is_reporting(self, station_id: str) -> bool:
        """Return whether a station has sent readings recently."""
        readings = await self._api.async_get_latest_readings(station_id)
        return bool(
            readings.time and dt_util.utcnow() - readings.time < RECENT_READINGS
        )

    async def _async_first_reporting(self, nearest: list[Station]) -> str:
        """Return the nearest station that is reporting, or else the nearest.

        Some stations stop sending readings for long periods, so the
        preselected one should not be one of them.
        """
        for station in nearest[:DEFAULT_CANDIDATES]:
            try:
                if await self._async_is_reporting(station.station_id):
                    return station.station_id
            except EuskalmetError:
                break
        return nearest[0].station_id

    def _station_distance(self, station: Station) -> float:
        """Return the distance to a station already in the list."""
        return self._distances[station.station_id]

    def _distance(self, station: Station) -> float | None:
        """Return the distance from Home Assistant to a station in km."""
        if station.latitude is None or station.longitude is None:
            return None
        meters = distance(
            self.hass.config.latitude,
            self.hass.config.longitude,
            station.latitude,
            station.longitude,
        )
        return None if meters is None else meters / 1000

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick the forecast location and the warning zone."""
        station = self._station
        if station is None:
            return await self.async_step_station()
        if not self._locations:
            try:
                self._locations = await self._api.async_get_all_locations()
            except EuskalmetError as err:
                return self.async_abort(reason=_error_key(err))

        if user_input is not None:
            location = _location_options(user_input[CONF_LOCATION])
            alert_zone = user_input[CONF_ALERT_ZONE].upper()
            if self.source == SOURCE_RECONFIGURE:
                entry = self._get_reconfigure_entry()
                await _async_move_station(
                    self.hass, entry, entry.data[CONF_STATION_ID], station.station_id
                )
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=station.station_id,
                    title=station.name,
                    data_updates={CONF_STATION_ID: station.station_id},
                    options={**entry.options, **location, CONF_ALERT_ZONE: alert_zone},
                )
            return self.async_create_entry(
                title=station.name,
                data={
                    CONF_PRIVATE_KEY: self._private_key,
                    CONF_STATION_ID: station.station_id,
                },
                options={
                    **location,
                    CONF_ALERT_ZONE: alert_zone,
                    CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
                },
            )

        suggested = suggest_location(station.municipality, self._locations)
        zone = suggest_alert_zone(
            station.province, suggested.split("/")[0] if suggested else None
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_LOCATION): _location_selector(
                    self._locations, suggested
                ),
                vol.Required(CONF_ALERT_ZONE): ALERT_ZONE_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="location",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {CONF_LOCATION: suggested, CONF_ALERT_ZONE: zone and zone.lower()},
            ),
            description_placeholders={"station": station.name},
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Move an entry to another station, keeping its entities."""
        private_key = self._get_reconfigure_entry().data[CONF_PRIVATE_KEY]
        self._private_key = private_key
        self._client = await async_create_client(self.hass, private_key)
        return await self.async_step_station()

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],  # noqa: ARG002
    ) -> ConfigFlowResult:
        """Handle a rejected or revoked key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new private key."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            private_key = user_input[CONF_PRIVATE_KEY].strip()
            if error := await self._async_validate_key(private_key):
                errors["base"] = error
            else:
                old_key = entry.data.get(CONF_PRIVATE_KEY)
                for other in self._async_current_entries(include_ignore=False):
                    if (
                        other is not entry
                        and other.data.get(CONF_PRIVATE_KEY) == old_key
                    ):
                        self.hass.config_entries.async_update_entry(
                            other, data={**other.data, CONF_PRIVATE_KEY: private_key}
                        )
                        self.hass.config_entries.async_schedule_reload(other.entry_id)
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PRIVATE_KEY: private_key}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PRIVATE_KEY): KEY_SELECTOR}),
            errors=errors,
            description_placeholders={"url": KEY_PORTAL_URL, "station": entry.title},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,  # noqa: ARG004
    ) -> EuskalmetOptionsFlow:
        """Return the options flow."""
        return EuskalmetOptionsFlow()


class EuskalmetOptionsFlow(OptionsFlowWithReload):
    """Handle the options of a station."""

    def __init__(self) -> None:
        """Initialize the options flow."""
        self._client: EuskalmetClient | None = None
        self._locations: list[Location] = []

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the update interval, forecast location and warning zone."""
        entry: EuskalmetConfigEntry = self.config_entry
        if self._client is None:
            # The entry may not be loaded, so it may have no client to share.
            self._client = await async_create_client(
                self.hass, entry.data[CONF_PRIVATE_KEY]
            )
        client = self._client
        if not self._locations:
            try:
                self._locations = await client.async_get_all_locations()
            except EuskalmetError:
                return self.async_abort(reason="cannot_connect")

        current = f"{entry.options[CONF_ZONE_ID]}/{entry.options[CONF_LOCATION_ID]}"
        if user_input is not None:
            # Built anew, so keys no longer used are dropped.
            options = {
                CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                CONF_ALERT_ZONE: user_input[CONF_ALERT_ZONE].upper(),
                **_location_options(user_input[CONF_LOCATION]),
            }
            return self.async_create_entry(data=options)

        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL): SCAN_INTERVAL_SELECTOR,
                vol.Required(CONF_LOCATION): _location_selector(
                    self._locations, current
                ),
                vol.Required(CONF_ALERT_ZONE): ALERT_ZONE_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {
                    CONF_SCAN_INTERVAL: entry.options.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                    ),
                    CONF_LOCATION: current,
                    CONF_ALERT_ZONE: entry.options[CONF_ALERT_ZONE].lower(),
                },
            ),
        )
