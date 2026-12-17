"""Base entity: one device per configured energy site; state comes from the manager."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_SITE_NAME, DOMAIN


class WallChargerEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, key: str) -> None:
        self.entry, self.mgr = entry, entry.runtime_data
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, str(entry.unique_id))}, manufacturer="Tesla",
                                            model="Wall Connector schedule",
                                            name=f'Wall Charger {entry.data.get(CONF_SITE_NAME) or entry.unique_id}')

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.mgr.async_add_listener(self.async_write_ha_state))
