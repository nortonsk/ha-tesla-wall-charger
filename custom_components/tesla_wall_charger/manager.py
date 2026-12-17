"""State of one energy site's Wall Connectors: mode, regular window, charge-now window; persisted, applied on change.

The Fleet API cannot read the schedule back, so this integration is the source of truth: every change is written to
the connector(s) and to HA storage. Charge now remembers the previous mode and reverts at its end - also after an HA
restart (a missed revert is applied at start-up).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import schedule
from .api import FleetApi, WallChargerError, fleet_loaded
from .const import (
    DEFAULT_CHARGE_NOW_HOURS,
    DEFAULT_END,
    DEFAULT_START,
    DOMAIN,
    MODE_CHARGE_NOW,
    MODE_SCHEDULED,
    MODES,
    RETRY_REVERT,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)


def storage_key(entry_id: str) -> str:
    return f"{DOMAIN}.{entry_id}"


class WallChargerManager:
    """Desired schedule of one energy site; writes it to every selected Wall Connector."""

    def __init__(self, hass: HomeAssistant, entry_id: str, site_id: int, dins: list[str], api: FleetApi) -> None:
        self.hass, self.site_id, self.dins, self.api = hass, site_id, dins, api
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, storage_key(entry_id))
        self.mode = MODE_SCHEDULED
        self.previous_mode = MODE_SCHEDULED
        self.start = DEFAULT_START
        self.end = DEFAULT_END
        self.hours = DEFAULT_CHARGE_NOW_HOURS
        self.charge_now_start: datetime | None = None
        self.charge_now_until: datetime | None = None
        self.last_applied: datetime | None = None
        self.last_result = "never applied"
        self.available = fleet_loaded(hass)
        self._listeners: list[Callable[[], None]] = []
        self._unsub_revert: CALLBACK_TYPE | None = None

    # ---- persistence ----
    async def async_load(self) -> None:
        d = await self._store.async_load() or {}
        self.mode = d.get("mode", self.mode)
        self.previous_mode = d.get("previous_mode", self.previous_mode)
        self.start, self.end = d.get("start", self.start), d.get("end", self.end)
        self.hours = float(d.get("hours", self.hours))
        self.charge_now_start = _parse(d.get("charge_now_start"))
        self.charge_now_until = _parse(d.get("charge_now_until"))
        self.last_applied = _parse(d.get("last_applied"))
        self.last_result = d.get("last_result", self.last_result)
        if self.mode == MODE_CHARGE_NOW:
            if self.charge_now_until and self.charge_now_until > dt_util.utcnow():
                self._schedule_revert()
            else:  # the end passed while HA was down
                _LOGGER.info("Charge now ended while Home Assistant was stopped, reverting to %s", self.previous_mode)
                self.hass.async_create_task(self._async_revert(None), eager_start=False)

    async def _async_save(self) -> None:
        def iso(v: datetime | None) -> str | None:
            return v.isoformat() if v else None

        await self._store.async_save(
            {
                "mode": self.mode,
                "previous_mode": self.previous_mode,
                "start": self.start,
                "end": self.end,
                "hours": self.hours,
                "charge_now_start": iso(self.charge_now_start),
                "charge_now_until": iso(self.charge_now_until),
                "last_applied": iso(self.last_applied),
                "last_result": self.last_result,
            }
        )

    # ---- listeners (entities) ----
    @callback
    def async_add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    @callback
    def async_update_availability(self) -> None:
        """Entities are available while the tesla_fleet integration (token source) is loaded; log each change once."""
        available = fleet_loaded(self.hass)
        if available == self.available:
            return
        self.available = available
        if available:
            _LOGGER.info("Tesla Fleet integration is loaded again, Wall Charger site %s is available", self.site_id)
        else:
            _LOGGER.info("Tesla Fleet integration is not loaded, Wall Charger site %s is unavailable", self.site_id)
        self._notify()

    # ---- schedule ----
    def _regular(self) -> list[dict]:
        return schedule.window(time.fromisoformat(self.start), time.fromisoformat(self.end))

    def _charge_now_periods(self) -> list[dict] | None:
        if self.mode != MODE_CHARGE_NOW or not self.charge_now_start:
            return None
        periods, _ = schedule.charge_now_window(dt_util.as_local(self.charge_now_start), self.hours)
        return periods

    async def async_apply(self) -> None:
        """Write the desired schedule to every Wall Connector of the site."""
        enable, periods = schedule.desired(self.mode, self._regular(), self._charge_now_periods())
        try:
            for din in self.dins:
                await self.api.configure_schedule(self.site_id, din, enable, periods)
        except WallChargerError as err:
            self.last_result = f"error: {err}"
            await self._async_save()
            self._notify()
            raise
        self.last_applied = dt_util.utcnow()
        self.last_result = f"ok: {self.mode}" + (
            f" until {dt_util.as_local(self.charge_now_until):%H:%M}"
            if self.mode == MODE_CHARGE_NOW and self.charge_now_until
            else ""
        )
        _LOGGER.debug("Site %s: %s", self.site_id, self.last_result)
        await self._async_save()
        self._notify()

    async def async_set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_mode", translation_placeholders={"mode": mode}
            )
        if mode == MODE_CHARGE_NOW:
            await self.async_charge_now(None)
            return
        self._cancel_timer()
        self.mode, self.previous_mode = mode, mode
        self.charge_now_start = self.charge_now_until = None
        await self.async_apply()

    async def async_set_window(self, start: str | None = None, end: str | None = None) -> None:
        new_start, new_end = start or self.start, end or self.end
        try:
            schedule.window(time.fromisoformat(new_start), time.fromisoformat(new_end))
        except ValueError as err:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="window_empty") from err
        self.start, self.end = new_start, new_end
        await self.async_apply()

    async def async_set_hours(self, hours: float) -> None:
        self.hours = float(hours)
        await self._async_save()
        self._notify()

    async def async_charge_now(self, hours: float | None) -> None:
        """Temporary window from now; the revert is scheduled even when the write fails, so whatever reached a
        connector is taken back at the end."""
        if hours:
            self.hours = float(hours)
        if self.mode != MODE_CHARGE_NOW:
            self.previous_mode = self.mode
        now = dt_util.now()
        _, until = schedule.charge_now_window(now, self.hours)
        self.mode, self.charge_now_start, self.charge_now_until = (
            MODE_CHARGE_NOW,
            dt_util.as_utc(now),
            dt_util.as_utc(until),
        )
        try:
            await self.async_apply()
        finally:
            self._schedule_revert()

    async def async_cancel_charge_now(self) -> None:
        if self.mode == MODE_CHARGE_NOW:
            await self._async_revert(None)

    def _schedule_revert(self) -> None:
        self._cancel_timer()
        if self.charge_now_until:
            self._unsub_revert = async_track_point_in_utc_time(self.hass, self._async_revert, self.charge_now_until)

    def _cancel_timer(self) -> None:
        if self._unsub_revert:
            self._unsub_revert()
            self._unsub_revert = None

    async def _async_revert(self, _now: datetime | None) -> None:
        """End of charge now: back to the previous mode. On failure (connector offline, API down) keep the charge-now
        state and retry every RETRY_REVERT - never leave the temporary window in place silently."""
        self._cancel_timer()
        saved = (self.mode, self.charge_now_start, self.charge_now_until)
        self.mode = self.previous_mode if self.previous_mode != MODE_CHARGE_NOW else MODE_SCHEDULED
        self.charge_now_start = self.charge_now_until = None
        try:
            await self.async_apply()
        except WallChargerError as err:
            _LOGGER.warning("Revert after charge now failed, retrying in %s: %s", RETRY_REVERT, err)
            self.mode, self.charge_now_start, self.charge_now_until = saved
            await self._async_save()
            self._notify()
            self._unsub_revert = async_track_point_in_utc_time(
                self.hass, self._async_revert, dt_util.utcnow() + RETRY_REVERT
            )

    @callback
    def async_unload(self) -> None:
        self._cancel_timer()

    def as_dict(self) -> dict[str, Any]:
        """State for diagnostics."""
        return {
            "mode": self.mode,
            "previous_mode": self.previous_mode,
            "start": self.start,
            "end": self.end,
            "hours": self.hours,
            "charge_now_start": self.charge_now_start,
            "charge_now_until": self.charge_now_until,
            "last_applied": self.last_applied,
            "last_result": self.last_result,
            "available": self.available,
            "revert_scheduled": self._unsub_revert is not None,
        }


def _parse(value: str | None) -> datetime | None:
    return dt_util.parse_datetime(value) if value else None


type WallChargerConfigEntry = ConfigEntry[WallChargerManager]
