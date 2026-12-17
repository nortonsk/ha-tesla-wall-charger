"""End of charge now and result of the last command."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import WallChargerEntity
from .manager import WallChargerConfigEntry

PARALLEL_UPDATES = 0  # state comes from the manager, nothing is fetched


async def async_setup_entry(
    hass: HomeAssistant, entry: WallChargerConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([UntilSensor(entry, "charge_now_until"), ResultSensor(entry, "last_result")])


class UntilSensor(WallChargerEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        return self.mgr.charge_now_until


class ResultSensor(WallChargerEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> str:
        return self.mgr.last_result[:250]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "last_applied": self.mgr.last_applied,
            "wall_connectors": self.mgr.dins,
            "energy_site_id": self.mgr.site_id,
        }
