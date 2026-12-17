from datetime import time

from homeassistant.components.time import TimeEntity

from .entity import WallChargerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([WindowTime(entry, "schedule_start", "start"), WindowTime(entry, "schedule_end", "end")])


class WindowTime(WallChargerEntity, TimeEntity):
    _attr_icon = "mdi:clock-outline"

    def __init__(self, entry, key, field):
        super().__init__(entry, key)
        self.field = field

    @property
    def native_value(self) -> time:
        return time.fromisoformat(getattr(self.mgr, self.field))

    async def async_set_value(self, value: time) -> None:
        await self.mgr.async_set_window(**{self.field: value.strftime("%H:%M")})
