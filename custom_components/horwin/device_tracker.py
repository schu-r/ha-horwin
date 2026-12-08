"""Device tracker for the Horwin vehicle's GPS location."""

from __future__ import annotations

from homeassistant.components.device_tracker import TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import HorwinDataUpdateCoordinator
from .entity import HorwinVehicleEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HorwinDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        HorwinDeviceTracker(coordinator, vid) for vid in coordinator.data
    )


class HorwinDeviceTracker(HorwinVehicleEntity, TrackerEntity):
    """Reports the vehicle's last known GPS position."""

    _attr_translation_key = "location"

    def __init__(self, coordinator: HorwinDataUpdateCoordinator, vid: str) -> None:
        super().__init__(coordinator, vid)
        self._attr_unique_id = f"{vid}_location"

    @property
    def _location(self) -> dict:
        return self._status.get("location") or {}

    @property
    def latitude(self) -> float | None:
        value = self._location.get("latitude")
        return float(value) if value not in (None, "") else None

    @property
    def longitude(self) -> float | None:
        value = self._location.get("longitude")
        return float(value) if value not in (None, "") else None

    @property
    def available(self) -> bool:
        # the app itself only checks that lat/lon are present, not the
        # location.status flag (which appears to track something else,
        # e.g. the position-sharing toggle, not GPS fix validity)
        return (
            super().available
            and bool(self._location.get("latitude"))
            and bool(self._location.get("longitude"))
        )

    @property
    def source_type(self) -> str:
        return "gps"
