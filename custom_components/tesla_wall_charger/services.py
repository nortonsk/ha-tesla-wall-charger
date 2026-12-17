"""Actions (services) of the integration, registered once in async_setup (quality scale rule action-setup)."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_HOURS,
    DOMAIN,
    SERVICE_APPLY,
    SERVICE_CANCEL_CHARGE_NOW,
    SERVICE_CHARGE_NOW,
)
from .manager import WallChargerManager

BASE_SCHEMA = vol.Schema({vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string})
CHARGE_NOW_SCHEMA = BASE_SCHEMA.extend(
    {vol.Optional(ATTR_HOURS): vol.All(vol.Coerce(float), vol.Range(min=0.25, max=23))}
)


def _managers(hass: HomeAssistant, call: ServiceCall) -> list[WallChargerManager]:
    """Managers of the requested entry, or of every loaded entry when none is given."""
    wanted = call.data.get(ATTR_CONFIG_ENTRY_ID)
    if wanted:
        entry = hass.config_entries.async_get_entry(wanted)
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="entry_not_found",
                translation_placeholders={"entry_id": wanted},
            )
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="entry_not_loaded",
                translation_placeholders={"title": entry.title},
            )
        return [entry.runtime_data]
    managers = [e.runtime_data for e in hass.config_entries.async_loaded_entries(DOMAIN)]
    if not managers:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_loaded_entries")
    return managers


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""

    async def charge_now(call: ServiceCall) -> None:
        for mgr in _managers(hass, call):
            await mgr.async_charge_now(call.data.get(ATTR_HOURS))

    async def cancel_charge_now(call: ServiceCall) -> None:
        for mgr in _managers(hass, call):
            await mgr.async_cancel_charge_now()

    async def apply_schedule(call: ServiceCall) -> None:
        for mgr in _managers(hass, call):
            await mgr.async_apply()

    hass.services.async_register(DOMAIN, SERVICE_CHARGE_NOW, charge_now, schema=CHARGE_NOW_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_CANCEL_CHARGE_NOW, cancel_charge_now, schema=BASE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_APPLY, apply_schedule, schema=BASE_SCHEMA)
