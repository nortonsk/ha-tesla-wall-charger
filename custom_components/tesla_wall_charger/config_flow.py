"""Config flow: pick an energy site and its Wall Connectors from the Fleet API (manual DIN entry as fallback)."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import config_validation as cv

from .api import FleetApi, WallChargerError
from .const import CONF_DINS, CONF_ENERGY_SITE_ID, CONF_SITE_NAME, DOMAIN, TESLA_FLEET_DOMAIN


class WallChargerConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._sites: list[dict] = []
        self._site: dict | None = None
        self._wcs: list[dict] = []

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self.hass.config_entries.async_entries(TESLA_FLEET_DOMAIN):
            return self.async_abort(reason="tesla_fleet_missing")
        errors: dict[str, str] = {}
        if user_input is None:
            try:
                self._sites = await FleetApi(self.hass).energy_sites()
            except WallChargerError:
                return await self.async_step_manual()
            if not self._sites:
                return await self.async_step_manual()
        else:
            self._site = next(s for s in self._sites if str(s["energy_site_id"]) == user_input[CONF_ENERGY_SITE_ID])
            await self.async_set_unique_id(str(self._site["energy_site_id"]))
            self._abort_if_unique_id_configured()
            try:
                self._wcs = await FleetApi(self.hass).wall_connectors(self._site["energy_site_id"])
            except WallChargerError:
                errors["base"] = "cannot_connect"
            else:
                if not self._wcs:
                    errors["base"] = "no_wall_connectors"
                else:
                    return await self.async_step_wall_connectors()
        options = {str(s["energy_site_id"]): s["site_name"] for s in self._sites}
        return self.async_show_form(step_id="user", errors=errors,
                                    data_schema=vol.Schema({vol.Required(CONF_ENERGY_SITE_ID): vol.In(options)}))

    async def async_step_wall_connectors(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = {w["din"]: f'{w["name"]} ({w["din"]})' for w in self._wcs}
        if user_input is not None and user_input.get(CONF_DINS):
            return self.async_create_entry(title=self._site["site_name"], data={
                CONF_ENERGY_SITE_ID: self._site["energy_site_id"], CONF_SITE_NAME: self._site["site_name"],
                CONF_DINS: list(user_input[CONF_DINS])})
        return self.async_show_form(step_id="wall_connectors", data_schema=vol.Schema(
            {vol.Required(CONF_DINS, default=list(options)): cv.multi_select(options)}))

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            dins = [d.strip() for d in user_input[CONF_DINS].split(",") if d.strip()]
            await self.async_set_unique_id(str(user_input[CONF_ENERGY_SITE_ID]))
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=user_input.get(CONF_SITE_NAME) or str(user_input[CONF_ENERGY_SITE_ID]),
                                           data={CONF_ENERGY_SITE_ID: int(user_input[CONF_ENERGY_SITE_ID]),
                                                 CONF_SITE_NAME: user_input.get(CONF_SITE_NAME, ""), CONF_DINS: dins})
        return self.async_show_form(step_id="manual", data_schema=vol.Schema({
            vol.Required(CONF_ENERGY_SITE_ID): vol.Coerce(int), vol.Required(CONF_DINS): str,
            vol.Optional(CONF_SITE_NAME): str}))
