from __future__ import annotations

from typing import Any

from homeassistant.components.humidifier import (
    HumidifierDeviceClass,
    HumidifierEntity,
    HumidifierEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import mode_to_code
from .const import (
    CMD_MODE,
    CMD_POWER,
    CMD_TARGET_HUMIDITY,
    MAX_HUMIDITY,
    MIN_HUMIDITY,
    MODES,
)
from .coordinator import NuguConfigEntry
from .entity import NuguEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NuguConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(NuguDehumidifier(coordinator, dvc_id) for dvc_id in coordinator.data)


class NuguDehumidifier(NuguEntity, HumidifierEntity):
    _attr_name = None
    _attr_translation_key = "dehumidifier"
    _attr_device_class = HumidifierDeviceClass.DEHUMIDIFIER
    _attr_supported_features = HumidifierEntityFeature.MODES
    _attr_available_modes = MODES
    _attr_min_humidity = MIN_HUMIDITY
    _attr_max_humidity = MAX_HUMIDITY

    @property
    def is_on(self) -> bool | None:
        return self.device_state.is_on

    @property
    def mode(self) -> str | None:
        return self.device_state.mode

    @property
    def current_humidity(self) -> int | None:
        return self.device_state.humidity

    @property
    def target_humidity(self) -> int | None:
        return self.device_state.target_humidity

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_control(CMD_POWER, "on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_control(CMD_POWER, "off")

    async def async_set_humidity(self, humidity: int) -> None:
        await self._async_control(CMD_TARGET_HUMIDITY, str(humidity))

    async def async_set_mode(self, mode: str) -> None:
        await self._async_control(CMD_MODE, mode_to_code(mode))
