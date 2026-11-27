from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CMD_CHILD_LOCK
from .coordinator import NuguConfigEntry
from .entity import NuguEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NuguConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        NuguChildLockSwitch(coordinator, dvc_id, "childlock") for dvc_id in coordinator.data
    )


class NuguChildLockSwitch(NuguEntity, SwitchEntity):
    _attr_translation_key = "child_lock"
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool | None:
        return self.device_state.child_lock

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_control(CMD_CHILD_LOCK, "on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_control(CMD_CHILD_LOCK, "off")
