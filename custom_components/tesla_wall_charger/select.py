"""Charging mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import MODES
from .entity import WallChargerEntity
from .manager import WallChargerConfigEntry

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: WallChargerConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ModeSelect(entry, "mode")])


class ModeSelect(WallChargerEntity, SelectEntity):
    _attr_options = MODES

    @property
    def current_option(self) -> str:
        return self.mgr.mode

    async def async_select_option(self, option: str) -> None:
        await self.mgr.async_set_mode(option)
