"""The Horwin integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import HorwinApiClient, HorwinApiError, HorwinAuthError
from .const import CONF_DEVICE_UID, CONF_REGION, DOMAIN
from .coordinator import HorwinDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.DEVICE_TRACKER,
    Platform.SWITCH,
    Platform.BUTTON,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a Horwin config entry."""
    session = async_get_clientsession(hass)
    client = HorwinApiClient(
        session,
        region=entry.data[CONF_REGION],
        device_uid=entry.data.get(CONF_DEVICE_UID),
        access_token=entry.data.get("access_token"),
        refresh_token=entry.data.get("refresh_token"),
        user_id=entry.data.get("user_id"),
    )

    try:
        if not client.access_token:
            await client.async_login(
                entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD]
            )
        else:
            await client.async_refresh_token()
    except HorwinAuthError as err:
        raise ConfigEntryAuthFailed from err
    except HorwinApiError as err:
        raise ConfigEntryNotReady(f"Could not reach Horwin: {err}") from err

    _async_persist_tokens(hass, entry, client)

    coordinator = HorwinDataUpdateCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Horwin config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


def _async_persist_tokens(
    hass: HomeAssistant, entry: ConfigEntry, client: HorwinApiClient
) -> None:
    """Store refreshed tokens on the config entry so we don't re-login every restart."""
    hass.config_entries.async_update_entry(
        entry,
        data={
            **entry.data,
            CONF_DEVICE_UID: client.device_uid,
            "access_token": client.access_token,
            "refresh_token": client.refresh_token,
            "user_id": client.user_id,
        },
    )
