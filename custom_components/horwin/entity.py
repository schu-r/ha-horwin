"""Shared base entity for Horwin platforms."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HorwinDataUpdateCoordinator


class HorwinVehicleEntity(CoordinatorEntity[HorwinDataUpdateCoordinator]):
    """Base entity tied to a single vehicle (identified by vid)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HorwinDataUpdateCoordinator, vid: str) -> None:
        super().__init__(coordinator)
        self._vid = vid

    @property
    def _vehicle_data(self) -> dict[str, Any]:
        return self.coordinator.data.get(self._vid, {})

    @property
    def _vehicle(self) -> dict[str, Any]:
        return self._vehicle_data.get("vehicle", {})

    @property
    def _status(self) -> dict[str, Any]:
        return self._vehicle_data.get("status", {})

    @property
    def available(self) -> bool:
        return super().available and self._vid in (self.coordinator.data or {})

    @property
    def device_info(self) -> DeviceInfo:
        vehicle = self._vehicle
        name = vehicle.get("vehicleNickname") or vehicle.get("modelName") or "Horwin"
        return DeviceInfo(
            identifiers={(DOMAIN, self._vid)},
            name=name,
            manufacturer="Horwin",
            model=vehicle.get("modelName"),
            sw_version=vehicle.get("softwareVersion"),
            serial_number=vehicle.get("vin"),
        )
