"""Switches for the Horwin integration (power/lock, seat lock)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import HorwinApiError
from .const import CONTROL_TYPE_ENGINE, CONTROL_TYPE_SEAT_LOCK, DOMAIN
from .coordinator import HorwinDataUpdateCoordinator
from .entity import HorwinVehicleEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HorwinDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[HorwinVehicleEntity] = []
    for vid in coordinator.data:
        entities.append(HorwinPowerSwitch(coordinator, vid))
        entities.append(HorwinSeatLockSwitch(coordinator, vid))
    async_add_entities(entities)


class HorwinPowerSwitch(HorwinVehicleEntity, SwitchEntity):
    """Main power/lock toggle (maps to the 'engine' control command)."""

    _attr_translation_key = "power"
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, coordinator: HorwinDataUpdateCoordinator, vid: str) -> None:
        super().__init__(coordinator, vid)
        self._attr_unique_id = f"{vid}_power"

    @property
    def is_on(self) -> bool | None:
        power_status = self._status.get("powerStatus") or {}
        value = power_status.get("originalValue")
        if value is None:
            return None
        return str(value).lower() == "true"

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)

    async def _async_set(self, on: bool) -> None:
        try:
            await self.coordinator.client.async_control(
                self._vid, CONTROL_TYPE_ENGINE, {"on": on}
            )
        except HorwinApiError as err:
            raise HomeAssistantError(f"Horwin control command failed: {err}") from err
        await self.coordinator.async_request_refresh()


class HorwinSeatLockSwitch(HorwinVehicleEntity, SwitchEntity):
    """Seat box lock. On == locked/closed, off == unlocked ("OPEN").

    The app itself only ever compares seatBucketStatus against the literal
    string "OPEN" (see MotorcycleNewMainView.q()), so that's treated as the
    one confirmed "unlocked" value and anything else as locked.
    """

    _attr_translation_key = "seat_lock"
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, coordinator: HorwinDataUpdateCoordinator, vid: str) -> None:
        super().__init__(coordinator, vid)
        self._attr_unique_id = f"{vid}_seat_lock"

    @property
    def is_on(self) -> bool | None:
        status = self._status.get("seatBucketStatus")
        if status is None:
            return None
        return status != "OPEN"

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)

    async def _async_set(self, on: bool) -> None:
        try:
            await self.coordinator.client.async_control(
                self._vid, CONTROL_TYPE_SEAT_LOCK, {"on": on}
            )
        except HorwinApiError as err:
            raise HomeAssistantError(f"Horwin control command failed: {err}") from err
        await self.coordinator.async_request_refresh()
