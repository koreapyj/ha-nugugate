from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import NuguConfigEntry
from .entity import NuguEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NuguConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        NuguBucketSensor(coordinator, dvc_id, "fullbucket") for dvc_id in coordinator.data
    )


class NuguBucketSensor(NuguEntity, BinarySensorEntity):
    _attr_translation_key = "bucket_full"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        return self.device_state.bucket_full
