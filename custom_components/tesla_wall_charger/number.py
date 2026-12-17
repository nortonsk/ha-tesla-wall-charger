from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTime

from .entity import WallChargerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([HoursNumber(entry, "charge_now_hours")])


class HoursNumber(WallChargerEntity, NumberEntity):
    _attr_native_min_value = 0.5
    _attr_native_max_value = 23
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_icon = "mdi:timer-outline"

    @property
    def native_value(self) -> float:
        return self.mgr.hours

    async def async_set_native_value(self, value: float) -> None:
        await self.mgr.async_set_hours(value)
