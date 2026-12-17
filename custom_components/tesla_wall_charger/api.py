"""Tesla Fleet API client: token from the official tesla_fleet integration (never stored), region from the token."""
from __future__ import annotations

import logging
from typing import Any

from aiohttp import ClientError, ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session, async_get_config_entry_implementation
from homeassistant.util import dt as dt_util
from jwt import PyJWTError, decode

from .const import DEFAULT_REGION, REGION_BASE_URLS, REQUEST_TIMEOUT, TESLA_FLEET_DOMAIN, USER_AGENT
from .schedule import ERRORS, build_payload, response_error

_LOGGER = logging.getLogger(__name__)


class WallChargerError(HomeAssistantError):
    """Fleet API or Wall Connector error."""


async def async_access_token(hass: HomeAssistant) -> str:
    entries = [e for e in hass.config_entries.async_entries(TESLA_FLEET_DOMAIN) if not e.disabled_by]
    if not entries:
        raise WallChargerError("Set up the official Tesla Fleet integration first (it provides the token, scope energy_cmds).")
    entry = entries[0]
    session = OAuth2Session(hass, entry, await async_get_config_entry_implementation(hass, entry))
    await session.async_ensure_token_valid()
    return session.token["access_token"]


def base_url(token: str) -> str:
    try:
        region = str(decode(token, options={"verify_signature": False}).get("ou_code", DEFAULT_REGION)).lower()
    except PyJWTError:
        region = DEFAULT_REGION
    return REGION_BASE_URLS.get(region, REGION_BASE_URLS[DEFAULT_REGION])


class FleetApi:
    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def _request(self, method: str, path: str, json: dict | None = None) -> Any:
        token = await async_access_token(self.hass)
        url = base_url(token) + path
        try:
            async with async_get_clientsession(self.hass).request(
                method, url, json=json, timeout=ClientTimeout(total=REQUEST_TIMEOUT),
                headers={"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT},
            ) as r:
                if r.status == 401:
                    raise WallChargerError("Fleet API rejected the token (401) - reconnect the Tesla Fleet integration.")
                if r.status == 403:
                    raise WallChargerError("Fleet API: forbidden (403) - the Tesla Fleet login needs the energy_cmds scope.")
                if r.status >= 400:
                    raise WallChargerError(f"Fleet API answered {r.status}: {(await r.text())[:300]}")
                return await r.json(content_type=None)
        except ClientError as err:
            raise WallChargerError(f"Fleet API unreachable: {err}") from err

    async def energy_sites(self) -> list[dict]:
        """[{energy_site_id, site_name}] of the account (products of type energy)."""
        data = await self._request("GET", "/api/1/products")
        return [{"energy_site_id": p["energy_site_id"], "site_name": p.get("site_name") or str(p["energy_site_id"])}
                for p in (data or {}).get("response", []) if "energy_site_id" in p]

    async def wall_connectors(self, site_id: int) -> list[dict]:
        """[{din, name}] of the site's Wall Connectors (site_info components.wall_connectors)."""
        data = await self._request("GET", f"/api/1/energy_sites/{site_id}/site_info")
        comps = ((data or {}).get("response") or {}).get("components") or {}
        return [{"din": w["din"], "name": w.get("device_name") or w.get("part_name") or w["din"]}
                for w in comps.get("wall_connectors") or [] if w.get("din")]

    async def configure_schedule(self, site_id: int, din: str, enable: bool, periods: list[dict]) -> dict:
        offset = dt_util.now().utcoffset()
        payload = build_payload(din=din, enable_schedule=enable, day_time_periods=periods,
                                time_zone_id=self.hass.config.time_zone,
                                utc_offset_seconds=int(offset.total_seconds()) if offset else 0)
        data = await self._request("POST", f"/api/1/energy_sites/{site_id}/command", payload)
        result = data.get("response", data) if isinstance(data, dict) else data
        code = result.get("code") if isinstance(result, dict) else None
        if code not in (None, 0):
            raise WallChargerError(f"Fleet API refused the command (code {code}): {str(result)[:300]}")
        err = response_error(data)
        if err is not None and err != 1:
            raise WallChargerError(f"Wall Connector {din} refused the schedule: {ERRORS.get(err, err)}")
        _LOGGER.debug("schedule applied to %s (enable=%s, %d periods)", din, enable, len(periods))
        return data
