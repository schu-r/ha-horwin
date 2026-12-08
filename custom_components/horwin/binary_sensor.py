"""Binary sensors for the Horwin integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import HorwinDataUpdateCoordinator
from .entity import HorwinVehicleEntity


@dataclass(frozen=True, kw_only=True)
class HorwinBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], bool | None] = lambda data: None


def _charge_info(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("status", {}).get("chargeInfo") or {}


def _power_status(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("status", {}).get("powerStatus") or {}


BINARY_SENSOR_DESCRIPTIONS: tuple[HorwinBinarySensorDescription, ...] = (
    HorwinBinarySensorDescription(
        key="charging",
        translation_key="charging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        value_fn=lambda data: _charge_info(data).get("charging"),
    ),
    HorwinBinarySensorDescription(
        key="power_on",
        translation_key="power_on",
        device_class=BinarySensorDeviceClass.POWER,
        value_fn=lambda data: _power_status(data).get("originalValue") is not None
        and str(_power_status(data).get("originalValue")).lower() == "true",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HorwinDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        HorwinBinarySensor(coordinator, vid, description)
        for vid in coordinator.data
        for description in BINARY_SENSOR_DESCRIPTIONS
    ]
    async_add_entities(entities)


class HorwinBinarySensor(HorwinVehicleEntity, BinarySensorEntity):
    entity_description: HorwinBinarySensorDescription

    def __init__(
        self,
        coordinator: HorwinDataUpdateCoordinator,
        vid: str,
        description: HorwinBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, vid)
        self.entity_description = description
        self._attr_unique_id = f"{vid}_{description.key}"

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self._vehicle_data)
