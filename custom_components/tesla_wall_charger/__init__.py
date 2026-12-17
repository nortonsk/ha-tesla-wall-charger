"""Tesla Wall Charger: control the charge schedule of Tesla Wall Connector Gen 3 from Home Assistant.

The local Wall Connector API is read-only; the schedule (and "charging only in this window") lives on the connector and
is set through the Tesla Fleet API energy-site command `wc.configure_charge_schedule_request` - the same the Tesla app
sends. The OAuth token is borrowed from the official `tesla_fleet` integration (scope energy_cmds), never stored here.
Based on TheBarnHome/tesla-wc3-scheduller (MIT).
"""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .api import FleetApi
from .const import CONF_DINS, CONF_ENERGY_SITE_ID, DOMAIN, SERVICE_APPLY, SERVICE_CANCEL_CHARGE_NOW, SERVICE_CHARGE_NOW
from .manager import WallChargerManager

PLATFORMS = [Platform.SELECT, Platform.BUTTON, Platform.TIME, Platform.NUMBER, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    mgr = WallChargerManager(hass, entry.entry_id, int(entry.data[CONF_ENERGY_SITE_ID]), list(entry.data[CONF_DINS]),
                             FleetApi(hass))
    await mgr.async_load()
    entry.runtime_data = mgr
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.runtime_data.async_unload()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _managers(hass: HomeAssistant, call: ServiceCall) -> list[WallChargerManager]:
    entries = [e for e in hass.config_entries.async_loaded_entries(DOMAIN)]
    wanted = call.data.get("config_entry_id")
    out = [e.runtime_data for e in entries if not wanted or e.entry_id == wanted]
    if not out:
        raise HomeAssistantError("no Tesla Wall Charger site configured")
    return out


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_CHARGE_NOW):
        return
    base = {vol.Optional("config_entry_id"): cv.string}

    async def charge_now(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_charge_now(call.data.get("hours"))

    async def cancel(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_cancel_charge_now()

    async def apply(call: ServiceCall) -> None:
        for m in _managers(hass, call):
            await m.async_apply()

    hass.services.async_register(DOMAIN, SERVICE_CHARGE_NOW, charge_now, schema=vol.Schema(
        {**base, vol.Optional("hours"): vol.All(vol.Coerce(float), vol.Range(min=0.25, max=23))}))
    hass.services.async_register(DOMAIN, SERVICE_CANCEL_CHARGE_NOW, cancel, schema=vol.Schema(base))
    hass.services.async_register(DOMAIN, SERVICE_APPLY, apply, schema=vol.Schema(base))
