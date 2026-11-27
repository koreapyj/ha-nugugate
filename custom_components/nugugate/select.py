from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import AIRFLOW_CODES, CMD_AIRFLOW
from .coordinator import NuguConfigEntry
from .entity import NuguEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NuguConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        NuguAirflowSelect(coordinator, dvc_id, "airflow") for dvc_id in coordinator.data
    )


class NuguAirflowSelect(NuguEntity, SelectEntity):
    _attr_translation_key = "airflow"
    _attr_options = list(AIRFLOW_CODES)

    @property
    def current_option(self) -> str | None:
        return self.device_state.airflow

    async def async_select_option(self, option: str) -> None:
        await self._async_control(CMD_AIRFLOW, AIRFLOW_CODES[option])
