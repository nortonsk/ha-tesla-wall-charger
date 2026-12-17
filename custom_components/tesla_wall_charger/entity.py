"""Base entity: one device per configured energy site; state comes from the manager."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_SITE_NAME, DOMAIN
from .manager import WallChargerConfigEntry, WallChargerManager


class WallChargerEntity(Entity):
    """Push entity of one site; unavailable while the tesla_fleet integration (token source) is not loaded."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: WallChargerConfigEntry, key: str) -> None:
        self.entry = entry
        self.mgr: WallChargerManager = entry.runtime_data
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(entry.unique_id))},
            manufacturer="Tesla",
            model="Wall Connector schedule",
            name=f"Wall Charger {entry.data.get(CONF_SITE_NAME) or entry.unique_id}",
        )

    @property
    def available(self) -> bool:
        return self.mgr.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.mgr.async_add_listener(self.async_write_ha_state))
