"""Start and end of the regular schedule window."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import WallChargerEntity
from .manager import WallChargerConfigEntry

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: WallChargerConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([WindowTime(entry, "schedule_start", "start"), WindowTime(entry, "schedule_end", "end")])


class WindowTime(WallChargerEntity, TimeEntity):
    def __init__(self, entry: WallChargerConfigEntry, key: str, field: str) -> None:
        super().__init__(entry, key)
        self.field = field

    @property
    def native_value(self) -> time:
        return time.fromisoformat(getattr(self.mgr, self.field))

    async def async_set_value(self, value: time) -> None:
        await self.mgr.async_set_window(**{self.field: value.strftime("%H:%M")})
