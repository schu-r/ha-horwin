"""Sensors for the Horwin integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import HorwinDataUpdateCoordinator
from .entity import HorwinVehicleEntity


@dataclass(frozen=True, kw_only=True)
class HorwinSensorDescription(SensorEntityDescription):
    """Describes a Horwin sensor and how to read it from coordinator data."""

    value_fn: Callable[[dict[str, Any]], Any] = lambda data: None


def _charge_info(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("status", {}).get("chargeInfo") or {}


def _drive_status(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("status", {}).get("driveStatus") or {}


def _other_items_by_code(data: dict[str, Any], code: str) -> list[dict[str, Any]]:
    """otherItem is a generic list of StatusBean entries keyed by `code`.

    The app's main dashboard reads battery % and range from here
    (codes "bmsSOC" and "enduranceMileage") rather than from chargeInfo,
    which only reflects the current charging session.
    """
    items = data.get("status", {}).get("otherItem") or []
    return [item for item in items if item.get("code") == code]


def _bms_soc_average(data: dict[str, Any]) -> float | None:
    values: list[float] = []
    for item in _other_items_by_code(data, "bmsSOC"):
        try:
            values.append(float(item["value"]))
        except (TypeError, ValueError, KeyError):
            continue
    if not values:
        return None
    return sum(values) / len(values)


def _endurance_mileage(data: dict[str, Any]) -> float | None:
    items = _other_items_by_code(data, "enduranceMileage")
    if not items:
        return None
    try:
        return float(items[0]["value"])
    except (TypeError, ValueError, KeyError):
        return None


def _drive_status_text(data: dict[str, Any]) -> str | None:
    value = _drive_status(data).get("value")
    if value is None:
        return None
    return "parked" if value in ("GEAR_0", "GEAR_P") else "driving"


SENSOR_DESCRIPTIONS: tuple[HorwinSensorDescription, ...] = (
    HorwinSensorDescription(
        key="battery_level",
        translation_key="battery_level",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_bms_soc_average,
    ),
    HorwinSensorDescription(
        key="range",
        translation_key="range",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_endurance_mileage,
    ),
    HorwinSensorDescription(
        key="today_distance",
        translation_key="today_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.get("trip_today", {}).get("totalMileage"),
    ),
    HorwinSensorDescription(
        key="drive_status",
        translation_key="drive_status",
        entity_registry_enabled_default=False,
        value_fn=_drive_status_text,
    ),
    HorwinSensorDescription(
        key="seat_status",
        translation_key="seat_status",
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.get("status", {}).get("seatBucketStatus"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HorwinDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
        HorwinSensor(coordinator, vid, description)
        for vid in coordinator.data
        for description in SENSOR_DESCRIPTIONS
    ]
    async_add_entities(entities)


class HorwinSensor(HorwinVehicleEntity, SensorEntity):
    """A single data point read from the vehicle status payload."""

    entity_description: HorwinSensorDescription

    def __init__(
        self,
        coordinator: HorwinDataUpdateCoordinator,
        vid: str,
        description: HorwinSensorDescription,
    ) -> None:
        super().__init__(coordinator, vid)
        self.entity_description = description
        self._attr_unique_id = f"{vid}_{description.key}"

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self._vehicle_data)
