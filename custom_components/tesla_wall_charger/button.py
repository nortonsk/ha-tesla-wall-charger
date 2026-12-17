from homeassistant.components.button import ButtonEntity

from .entity import WallChargerEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ChargeNowButton(entry, "charge_now"), CancelButton(entry, "cancel_charge_now")])


class ChargeNowButton(WallChargerEntity, ButtonEntity):
    _attr_icon = "mdi:lightning-bolt"

    async def async_press(self) -> None:
        await self.mgr.async_charge_now(None)


class CancelButton(WallChargerEntity, ButtonEntity):
    _attr_icon = "mdi:cancel"

    async def async_press(self) -> None:
        await self.mgr.async_cancel_charge_now()
