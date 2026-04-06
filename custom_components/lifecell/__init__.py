"""Lifecell integration for Home Assistant."""

from __future__ import annotations

import logging

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import LifecellApiClient
from .const import (
    APPLICATION_KEY,
    BASE_URI,
    CONF_MSISDN,
    CONF_PASSWORD,
    DOMAIN,
)
from .coordinator import LifecellDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Lifecell from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    msisdn: str = entry.data[CONF_MSISDN]
    password: str = entry.data[CONF_PASSWORD]

    # Use the shared HA aiohttp session (managed by HA, no need to close manually)
    session = async_get_clientsession(hass)

    client = LifecellApiClient(
        session=session,
        base_uri=BASE_URI,
        msisdn=msisdn,
        password=password,
        app_key=APPLICATION_KEY,
    )

    coordinator = LifecellDataUpdateCoordinator(
        hass=hass,
        client=client,
        msisdn=msisdn,
    )

    # Perform the first data fetch; raises ConfigEntryNotReady on failure
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Lifecell config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)

    return unload_ok
