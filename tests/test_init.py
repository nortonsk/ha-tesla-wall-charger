"""Setup, unload, actions, charge now -> revert, failure handling, availability."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.tesla_wall_charger.api import WallChargerError
from custom_components.tesla_wall_charger.const import DOMAIN, RETRY_REVERT

from .conftest import DIN, SITE_ID, setup_integration


def entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    eid = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{SITE_ID}_{key}")
    assert eid
    return eid


def last_call(mock_api) -> tuple:
    """(site_id, din, enable, periods) of the last configure_schedule call."""
    return mock_api["configure_schedule"].await_args.args


async def test_setup_and_unload(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get(entity_id(hass, "select", "mode")).state == "scheduled"
    assert hass.states.get(entity_id(hass, "time", "schedule_start")).state == "22:00:00"
    assert hass.services.has_service(DOMAIN, "charge_now")
    mock_api["configure_schedule"].assert_not_awaited()  # nothing is written at start-up

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    assert hass.services.has_service(DOMAIN, "charge_now")  # registered in async_setup


async def test_setup_without_tesla_fleet(hass: HomeAssistant, config_entry, mock_api) -> None:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR


async def test_select_mode_writes_schedule(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    await hass.services.async_call(
        "select", "select_option", {"entity_id": entity_id(hass, "select", "mode"), "option": "always"}, blocking=True
    )
    site, din, enable, periods = last_call(mock_api)
    assert (site, din, enable) == (SITE_ID, DIN, False)
    assert periods  # the connector refuses an empty list
    assert hass.states.get(entity_id(hass, "sensor", "last_result")).state == "ok: always"


async def test_window_validation(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    with pytest.raises(ServiceValidationError) as exc:
        await hass.services.async_call(
            "time",
            "set_value",
            {"entity_id": entity_id(hass, "time", "schedule_start"), "time": "06:00"},
            blocking=True,
        )
    assert exc.value.translation_key == "window_empty"
    assert config_entry.runtime_data.start == "22:00"  # unchanged
    mock_api["configure_schedule"].assert_not_awaited()

    await hass.services.async_call(
        "time", "set_value", {"entity_id": entity_id(hass, "time", "schedule_end"), "time": "05:30"}, blocking=True
    )
    assert last_call(mock_api)[3][0]["time_periods"] == [
        {"start_seconds": 79200, "end_seconds": 86400},
        {"start_seconds": 0, "end_seconds": 19800},
    ]


async def test_charge_now_reverts(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, fleet_entry, config_entry, mock_api
) -> None:
    await setup_integration(hass, config_entry)
    await hass.services.async_call(DOMAIN, "charge_now", {"hours": 1}, blocking=True)
    mgr = config_entry.runtime_data
    _, _, enable, periods = last_call(mock_api)
    assert enable is True
    assert len(periods) == 2  # regular window + temporary window
    assert hass.states.get(entity_id(hass, "select", "mode")).state == "charge_now"
    until = mgr.charge_now_until
    assert until is not None
    assert (
        hass.states.get(entity_id(hass, "sensor", "charge_now_until")).state == until.replace(microsecond=0).isoformat()
    )

    freezer.move_to(until + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mgr.mode == "scheduled"
    assert mgr.charge_now_until is None
    _, _, enable, periods = last_call(mock_api)
    assert enable is True
    assert len(periods) == 1
    assert mock_api["configure_schedule"].await_count == 2


async def test_revert_failure_keeps_state_and_retries(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, fleet_entry, config_entry, mock_api
) -> None:
    await setup_integration(hass, config_entry)
    mgr = config_entry.runtime_data
    await mgr.async_set_mode("always")
    await hass.services.async_call(DOMAIN, "charge_now", {"hours": 2}, blocking=True)
    until = mgr.charge_now_until

    mock_api["configure_schedule"].side_effect = WallChargerError("cannot_connect", error="offline")
    freezer.move_to(until + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mgr.mode == "charge_now"  # kept, not silently dropped
    assert mgr.charge_now_until == until
    assert mgr.last_result.startswith("error:")

    mock_api["configure_schedule"].side_effect = None
    freezer.tick(RETRY_REVERT + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mgr.mode == "always"  # back to the mode before charge now
    assert last_call(mock_api)[2] is False


async def test_charge_now_failure_still_schedules_revert(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, fleet_entry, config_entry, mock_api
) -> None:
    await setup_integration(hass, config_entry)
    mgr = config_entry.runtime_data
    mock_api["configure_schedule"].side_effect = WallChargerError("connector_refused", din=DIN, error="INTERNAL")
    with pytest.raises(HomeAssistantError) as exc:
        await hass.services.async_call(DOMAIN, "charge_now", {}, blocking=True)
    assert exc.value.translation_key == "connector_refused"
    assert mgr.as_dict()["revert_scheduled"] is True

    mock_api["configure_schedule"].side_effect = None
    freezer.move_to(mgr.charge_now_until + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mgr.mode == "scheduled"


async def test_cancel_charge_now_button(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id(hass, "button", "charge_now")}, blocking=True
    )
    assert config_entry.runtime_data.mode == "charge_now"
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id(hass, "button", "cancel_charge_now")}, blocking=True
    )
    assert config_entry.runtime_data.mode == "scheduled"
    assert config_entry.runtime_data.as_dict()["revert_scheduled"] is False


async def test_missed_revert_applied_at_startup(
    hass: HomeAssistant, hass_storage: dict, fleet_entry, config_entry, mock_api
) -> None:
    past = dt_util.utcnow() - timedelta(hours=1)
    hass_storage[f"{DOMAIN}.{config_entry.entry_id}"] = {
        "version": 1,
        "key": f"{DOMAIN}.{config_entry.entry_id}",
        "data": {
            "mode": "charge_now",
            "previous_mode": "always",
            "start": "01:00",
            "end": "05:00",
            "hours": 3,
            "charge_now_start": (past - timedelta(hours=3)).isoformat(),
            "charge_now_until": past.isoformat(),
        },
    }
    await setup_integration(hass, config_entry)
    mgr = config_entry.runtime_data
    assert mgr.mode == "always"
    assert mgr.start == "01:00"
    assert last_call(mock_api)[2] is False


async def test_hours_number(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id(hass, "number", "charge_now_hours"), "value": 2.5}, blocking=True
    )
    assert config_entry.runtime_data.hours == 2.5
    mock_api["configure_schedule"].assert_not_awaited()


async def test_service_errors(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    with pytest.raises(ServiceValidationError) as exc:
        await hass.services.async_call(DOMAIN, "apply_schedule", {"config_entry_id": "nope"}, blocking=True)
    assert exc.value.translation_key == "entry_not_found"

    await hass.services.async_call(DOMAIN, "apply_schedule", {"config_entry_id": config_entry.entry_id}, blocking=True)
    mock_api["configure_schedule"].assert_awaited_once()

    await hass.config_entries.async_unload(config_entry.entry_id)
    with pytest.raises(ServiceValidationError) as exc:
        await hass.services.async_call(
            DOMAIN, "apply_schedule", {"config_entry_id": config_entry.entry_id}, blocking=True
        )
    assert exc.value.translation_key == "entry_not_loaded"
    with pytest.raises(ServiceValidationError) as exc:
        await hass.services.async_call(DOMAIN, "cancel_charge_now", {}, blocking=True)
    assert exc.value.translation_key == "no_loaded_entries"


async def test_unavailable_when_tesla_fleet_not_loaded(
    hass: HomeAssistant, fleet_entry: MockConfigEntry, config_entry, mock_api
) -> None:
    await setup_integration(hass, config_entry)
    mode = entity_id(hass, "select", "mode")
    assert hass.states.get(mode).state == "scheduled"

    fleet_entry.mock_state(hass, ConfigEntryState.SETUP_RETRY)
    await hass.async_block_till_done()
    assert hass.states.get(mode).state == STATE_UNAVAILABLE

    fleet_entry.mock_state(hass, ConfigEntryState.LOADED)
    await hass.async_block_till_done()
    assert hass.states.get(mode).state == "scheduled"


async def test_remove_entry_drops_storage(
    hass: HomeAssistant, hass_storage: dict, fleet_entry, config_entry, mock_api
) -> None:
    await setup_integration(hass, config_entry)
    await config_entry.runtime_data.async_set_mode("always")
    await hass.async_block_till_done()
    key = f"{DOMAIN}.{config_entry.entry_id}"
    assert key in hass_storage
    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage
