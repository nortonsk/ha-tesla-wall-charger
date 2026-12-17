"""Diagnostics: configuration and schedule state; DINs and the energy site id are partly redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .api import fleet_entries
from .const import CONF_DINS, CONF_ENERGY_SITE_ID, CONF_SITE_NAME
from .manager import WallChargerConfigEntry

TO_REDACT = {CONF_SITE_NAME, "title", "unique_id"}


def partial(value: Any) -> str:
    """Keep the last 4 characters (enough to tell connectors apart), mask the rest."""
    text = str(value)
    return "**REDACTED**" if len(text) <= 4 else "*" * (len(text) - 4) + text[-4:]


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: WallChargerConfigEntry) -> dict[str, Any]:
    mgr = entry.runtime_data
    data = dict(entry.data)
    data[CONF_ENERGY_SITE_ID] = partial(data.get(CONF_ENERGY_SITE_ID))
    data[CONF_DINS] = [partial(d) for d in data.get(CONF_DINS, [])]
    state = mgr.as_dict()
    result = str(state["last_result"])
    for secret in [*mgr.dins, str(mgr.site_id)]:
        result = result.replace(secret, partial(secret))
    state["last_result"] = result
    return {
        "entry": async_redact_data({"title": entry.title, "version": entry.version, "data": data}, TO_REDACT),
        "state": state,
        "tesla_fleet_entries": [e.state.value for e in fleet_entries(hass)],
    }
