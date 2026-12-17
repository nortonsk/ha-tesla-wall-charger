"""Tesla Wall Charger: control the charge schedule of Tesla Wall Connector Gen 3 from Home Assistant.

The local Wall Connector API is read-only; the schedule (and "charging only in this window") lives on the connector and
is set through the Tesla Fleet API energy-site command `wc.configure_charge_schedule_request` - the same the Tesla app
sends. The OAuth token is borrowed from the official `tesla_fleet` integration (scope energy_cmds), never stored here.
Based on TheBarnHome/tesla-wc3-scheduller (MIT).
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .api import FleetApi, fleet_entries
from .const import CONF_DINS, CONF_ENERGY_SITE_ID, DOMAIN, STORAGE_VERSION
from .manager import WallChargerConfigEntry, WallChargerManager, storage_key
from .services import async_setup_services

PLATFORMS = [Platform.SELECT, Platform.BUTTON, Platform.TIME, Platform.NUMBER, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions once, independent of config entries."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WallChargerConfigEntry) -> bool:
    fleet = fleet_entries(hass)
    if not fleet:
        raise ConfigEntryError(translation_domain=DOMAIN, translation_key="tesla_fleet_missing")
    mgr = WallChargerManager(
        hass, entry.entry_id, int(entry.data[CONF_ENERGY_SITE_ID]), list(entry.data[CONF_DINS]), FleetApi(hass)
    )
    await mgr.async_load()
    entry.runtime_data = mgr
    entry.async_on_unload(mgr.async_unload)
    for fleet_entry in fleet:  # entities follow the token source's state
        entry.async_on_unload(fleet_entry.async_on_state_change(mgr.async_update_availability))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WallChargerConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: WallChargerConfigEntry) -> None:
    """Drop the stored schedule state of a removed site."""
    await Store(hass, STORAGE_VERSION, storage_key(entry.entry_id)).async_remove()
