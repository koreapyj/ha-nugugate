from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import DehumidifierState
from .const import DOMAIN
from .coordinator import NuguCoordinator


class NuguEntity(CoordinatorEntity[NuguCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: NuguCoordinator, dvc_id: str, key: str | None = None) -> None:
        super().__init__(coordinator)
        self._dvc_id = dvc_id
        self._attr_unique_id = f"{dvc_id}_{key}" if key else dvc_id
        state = coordinator.data[dvc_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, dvc_id)},
            name=state.name or state.main_name,
            manufacturer=state.manufacturer,
            model=state.model,
            serial_number=state.serial,
        )

    @property
    def device_state(self) -> DehumidifierState:
        return self.coordinator.data[self._dvc_id]

    @property
    def available(self) -> bool:
        return (
            super().available and self._dvc_id in self.coordinator.data and self.device_state.online
        )

    async def _async_control(self, command: str, value: str) -> None:
        await self.coordinator.async_control(self._dvc_id, command, value)
