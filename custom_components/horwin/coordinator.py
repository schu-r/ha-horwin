"""Data update coordinator for the Horwin integration."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import HorwinApiClient, HorwinApiError, HorwinAuthError
from .const import DEFAULT_SCAN_INTERVAL_SECONDS

_LOGGER = logging.getLogger(__name__)


class HorwinDataUpdateCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Fetches vehicle list + status for every vehicle on the account."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: HorwinApiClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name="horwin",
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL_SECONDS),
        )
        self.entry = entry
        self.client = client

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            vehicles = await self.client.async_get_vehicles()
            result: dict[str, dict[str, Any]] = {}
            for vehicle in vehicles:
                vid = vehicle["vid"]
                status = await self.client.async_get_vehicle_status(vid)
                try:
                    trip_today = await self.client.async_get_trip_today(vid)
                except HorwinApiError as err:
                    _LOGGER.debug("trip/today failed for %s: %s", vid, err)
                    trip_today = None
                result[vid] = {
                    "vehicle": vehicle,
                    "status": status or {},
                    "trip_today": trip_today or {},
                }
            return result
        except HorwinAuthError as err:
            raise UpdateFailed(f"Authentication failed: {err}") from err
        except HorwinApiError as err:
            raise UpdateFailed(f"Error talking to Horwin API: {err}") from err
