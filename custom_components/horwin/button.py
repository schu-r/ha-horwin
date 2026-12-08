"""Buttons for the Horwin integration (horn, flash lights)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import HorwinApiError
from .const import CONTROL_TYPE_FIND_CAR, DOMAIN
from .coordinator import HorwinDataUpdateCoordinator
from .entity import HorwinVehicleEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: HorwinDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[HorwinVehicleEntity] = []
    for vid in coordinator.data:
        entities.append(HorwinFindCarButton(coordinator, vid, "horn", "HORN"))
        entities.append(HorwinFindCarButton(coordinator, vid, "flash_lights", "LIGHT"))
    async_add_entities(entities)


class HorwinFindCarButton(HorwinVehicleEntity, ButtonEntity):
    """Triggers the horn or the lights ('find my vehicle')."""

    def __init__(
        self,
        coordinator: HorwinDataUpdateCoordinator,
        vid: str,
        translation_key: str,
        opt: str,
    ) -> None:
        super().__init__(coordinator, vid)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{vid}_{translation_key}"
        self._opt = opt

    async def async_press(self) -> None:
        try:
            await self.coordinator.client.async_control(
                self._vid, CONTROL_TYPE_FIND_CAR, {"opt": self._opt}
            )
        except HorwinApiError as err:
            raise HomeAssistantError(f"Horwin control command failed: {err}") from err
