from homeassistant.components.select import SelectEntity

from .const import MODES
from .entity import WallChargerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ModeSelect(entry, "mode")])


class ModeSelect(WallChargerEntity, SelectEntity):
    _attr_options = MODES
    _attr_icon = "mdi:ev-station"

    @property
    def current_option(self):
        return self.mgr.mode

    async def async_select_option(self, option: str) -> None:
        await self.mgr.async_set_mode(option)
