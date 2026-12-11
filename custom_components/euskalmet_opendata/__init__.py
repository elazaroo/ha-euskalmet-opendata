"""The Euskalmet (Open Data) integration."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util.location import distance

from .api import (
    POLLEN_STATIONS,
    TIDE_LOCATIONS,
    EuskalmetAuthenticationError,
    EuskalmetClient,
    EuskalmetError,
    EuskalmetInvalidKeyError,
    EuskalmetNotFoundError,
    Location,
    Station,
)
from .const import (
    CONF_ALERT_ZONE,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_PRIVATE_KEY,
    CONF_STATION_ID,
    CONF_ZONE_ID,
    DOMAIN,
)
from .coordinator import (
    EuskalmetAlertCoordinator,
    EuskalmetCoastCoordinator,
    EuskalmetForecastCoordinator,
    EuskalmetPollenCoordinator,
    EuskalmetStationCoordinator,
    ForecastData,
    async_key_rejected,
    async_report_not_reporting,
    not_reporting_issue_id,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CAMERA,
    Platform.SENSOR,
    Platform.WEATHER,
]


@dataclass
class EuskalmetRuntimeData:
    """Runtime data of a config entry."""

    client: EuskalmetClient
    station: Station
    station_coordinator: EuskalmetStationCoordinator
    forecast_coordinator: EuskalmetForecastCoordinator
    alert_coordinator: EuskalmetAlertCoordinator
    coast_coordinator: EuskalmetCoastCoordinator
    pollen_coordinator: EuskalmetPollenCoordinator


type EuskalmetConfigEntry = ConfigEntry[EuskalmetRuntimeData]


async def async_create_client(hass: HomeAssistant, private_key: str) -> EuskalmetClient:
    """Return an API client using Home Assistant's shared HTTP session.

    Loading the key takes tens of milliseconds, so it is done in a thread.
    """
    session = async_get_clientsession(hass)
    return await hass.async_add_executor_job(EuskalmetClient, session, private_key)


def _nearest(station: Station, places: dict[str, tuple[str, float, float]]) -> str:
    """Return the key of the place closest to a station, or the first one."""
    if station.latitude is None or station.longitude is None:
        return next(iter(places))
    return min(
        places,
        key=lambda key: (
            distance(
                station.latitude, station.longitude, places[key][1], places[key][2]
            )
            or 0
        ),
    )


def nearest_tide_location(station: Station) -> str:
    """Return the tide location closest to a station."""
    return _nearest(station, TIDE_LOCATIONS)


def nearest_pollen_station(station: Station) -> str:
    """Return the municipality with the pollen trap closest to a station."""
    return _nearest(station, POLLEN_STATIONS)


async def async_setup_entry(hass: HomeAssistant, entry: EuskalmetConfigEntry) -> bool:
    """Set up a station from a config entry."""
    try:
        client = await async_create_client(hass, entry.data[CONF_PRIVATE_KEY])
        station = await client.async_get_station(entry.data[CONF_STATION_ID])
    except EuskalmetInvalidKeyError as err:
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="invalid_auth"
        ) from err
    except EuskalmetAuthenticationError as err:
        if await async_key_rejected(client):
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from err
    except EuskalmetNotFoundError as err:
        # The station was withdrawn: point the user to Reconfigure.
        async_report_not_reporting(hass, entry, entry.title)
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from err
    except EuskalmetError as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="cannot_connect"
        ) from err

    station_coordinator = EuskalmetStationCoordinator(hass, entry, client, station)
    location = Location(
        entry.options[CONF_ZONE_ID],
        entry.options[CONF_LOCATION_ID],
        entry.options.get(CONF_LOCATION_NAME),
    )
    forecast_coordinator = EuskalmetForecastCoordinator(hass, entry, client, location)
    alert_coordinator = EuskalmetAlertCoordinator(
        hass, entry, client, entry.options[CONF_ALERT_ZONE]
    )
    await asyncio.gather(
        station_coordinator.async_config_entry_first_refresh(),
        forecast_coordinator.async_optional_first_refresh(ForecastData([], [])),
        alert_coordinator.async_optional_first_refresh([]),
    )

    entry.runtime_data = EuskalmetRuntimeData(
        client=client,
        station=station,
        station_coordinator=station_coordinator,
        forecast_coordinator=forecast_coordinator,
        alert_coordinator=alert_coordinator,
        coast_coordinator=EuskalmetCoastCoordinator(
            hass, entry, client, nearest_tide_location(station)
        ),
        pollen_coordinator=EuskalmetPollenCoordinator(
            hass, entry, client, nearest_pollen_station(station)
        ),
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EuskalmetConfigEntry) -> bool:
    """Unload a config entry and withdraw its repair issue."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        ir.async_delete_issue(hass, DOMAIN, not_reporting_issue_id(entry.entry_id))
    return unloaded
