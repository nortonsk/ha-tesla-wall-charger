"""Charge now / cancel buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import WallChargerEntity
from .manager import WallChargerConfigEntry

PARALLEL_UPDATES = 1  # one command at a time per platform


async def async_setup_entry(
    hass: HomeAssistant, entry: WallChargerConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ChargeNowButton(entry, "charge_now"), CancelButton(entry, "cancel_charge_now")])


class ChargeNowButton(WallChargerEntity, ButtonEntity):
    async def async_press(self) -> None:
        await self.mgr.async_charge_now(None)


class CancelButton(WallChargerEntity, ButtonEntity):
    async def async_press(self) -> None:
        await self.mgr.async_cancel_charge_now()
