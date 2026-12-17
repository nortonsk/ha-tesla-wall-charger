"""Config flow: pick an energy site and its Wall Connectors from the Fleet API (manual DIN entry as fallback).

Reconfigure changes the selected Wall Connectors of a configured site.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import config_validation as cv

from .api import FleetApi, WallChargerError, fleet_entries
from .const import CONF_DINS, CONF_ENERGY_SITE_ID, CONF_SITE_NAME, DOMAIN

_LOGGER = logging.getLogger(__name__)


def _parse_dins(value: str | list[str]) -> list[str]:
    """DINs from a multi-select list or a comma separated text, de-duplicated, order kept."""
    items = value if isinstance(value, list) else value.split(",")
    return list(dict.fromkeys(d.strip() for d in items if d and d.strip()))


class WallChargerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up one energy site."""

    VERSION = 1

    def __init__(self) -> None:
        self._sites: list[dict] = []
        self._site: dict | None = None
        self._wcs: list[dict] = []

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not fleet_entries(self.hass):
            return self.async_abort(reason="tesla_fleet_missing")
        errors: dict[str, str] = {}
        if user_input is None:
            try:
                self._sites = await FleetApi(self.hass).energy_sites()
            except WallChargerError as err:
                _LOGGER.debug("Listing energy sites failed, manual setup: %s", err)
                return await self.async_step_manual()
            if not self._sites:
                return await self.async_step_manual()
        else:
            self._site = next(s for s in self._sites if str(s["energy_site_id"]) == user_input[CONF_ENERGY_SITE_ID])
            await self.async_set_unique_id(str(self._site["energy_site_id"]))
            self._abort_if_unique_id_configured()
            try:
                self._wcs = await FleetApi(self.hass).wall_connectors(self._site["energy_site_id"])
            except WallChargerError as err:
                _LOGGER.debug("Listing Wall Connectors failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                if not self._wcs:
                    errors["base"] = "no_wall_connectors"
                else:
                    return await self.async_step_wall_connectors()
        options = {str(s["energy_site_id"]): s["site_name"] for s in self._sites}
        return self.async_show_form(
            step_id="user",
            errors=errors,
            data_schema=vol.Schema({vol.Required(CONF_ENERGY_SITE_ID): vol.In(options)}),
        )

    async def async_step_wall_connectors(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._site is not None
        errors: dict[str, str] = {}
        options = {w["din"]: f"{w['name']} ({w['din']})" for w in self._wcs}
        if user_input is not None:
            dins = _parse_dins(user_input.get(CONF_DINS) or [])
            if dins:
                return self.async_create_entry(
                    title=self._site["site_name"],
                    data={
                        CONF_ENERGY_SITE_ID: self._site["energy_site_id"],
                        CONF_SITE_NAME: self._site["site_name"],
                        CONF_DINS: dins,
                    },
                )
            errors["base"] = "no_dins"
        return self.async_show_form(
            step_id="wall_connectors",
            errors=errors,
            data_schema=vol.Schema({vol.Required(CONF_DINS, default=list(options)): cv.multi_select(options)}),
        )

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            dins = _parse_dins(user_input[CONF_DINS])
            if not dins:
                errors["base"] = "no_dins"
            else:
                site_id = int(user_input[CONF_ENERGY_SITE_ID])
                await self.async_set_unique_id(str(site_id))
                self._abort_if_unique_id_configured()
                name = (user_input.get(CONF_SITE_NAME) or "").strip()
                return self.async_create_entry(
                    title=name or str(site_id),
                    data={CONF_ENERGY_SITE_ID: site_id, CONF_SITE_NAME: name, CONF_DINS: dins},
                )
        return self.async_show_form(
            step_id="manual",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ENERGY_SITE_ID): vol.Coerce(int),
                    vol.Required(CONF_DINS): str,
                    vol.Optional(CONF_SITE_NAME): str,
                }
            ),
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the Wall Connectors of a configured site (list from the Fleet API, text entry as fallback)."""
        entry = self._get_reconfigure_entry()
        current: list[str] = list(entry.data[CONF_DINS])
        errors: dict[str, str] = {}
        if user_input is not None:
            dins = _parse_dins(user_input.get(CONF_DINS) or [])
            if dins:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_DINS: dins})
            errors["base"] = "no_dins"
        try:
            wcs = await FleetApi(self.hass).wall_connectors(int(entry.data[CONF_ENERGY_SITE_ID]))
        except WallChargerError as err:
            _LOGGER.debug("Listing Wall Connectors failed, text entry: %s", err)
            wcs = []
        if wcs:
            options = {w["din"]: f"{w['name']} ({w['din']})" for w in wcs}
            options.update({d: d for d in current if d not in options})  # keep a connector the API no longer lists
            field: Any = cv.multi_select(options)
            default: Any = current
        else:
            field, default = str, ", ".join(current)
        return self.async_show_form(
            step_id="reconfigure",
            errors=errors,
            data_schema=vol.Schema({vol.Required(CONF_DINS, default=default): field}),
            description_placeholders={"site": entry.title},
        )
