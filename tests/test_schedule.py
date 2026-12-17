"""Unit tests of the pure schedule logic: python -m pytest tests (no Home Assistant needed)."""

import importlib.util
import pathlib
from datetime import datetime, time

import pytest

spec = importlib.util.spec_from_file_location(
    "schedule", pathlib.Path(__file__).parents[1] / "custom_components/tesla_wall_charger/schedule.py"
)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def test_window_same_day():
    assert s.window(time(22), time(23)) == [
        {"day_bitmask": 127, "time_periods": [{"start_seconds": 79200, "end_seconds": 82800}]}
    ]


def test_window_across_midnight_splits():
    w = s.window(time(22), time(6))
    assert w[0]["time_periods"] == [
        {"start_seconds": 79200, "end_seconds": 86400},
        {"start_seconds": 0, "end_seconds": 21600},
    ]
    assert s.window(time(22), time(0))[0]["time_periods"] == [{"start_seconds": 79200, "end_seconds": 86400}]


def test_window_rejects_empty():
    with pytest.raises(ValueError, match="start and end must differ"):
        s.window(time(5), time(5))


def test_charge_now_four_hours_across_midnight():
    periods, until = s.charge_now_window(datetime(2026, 12, 17, 22, 30, 15), 4)
    assert until == datetime(2026, 12, 18, 2, 30, 15)
    assert periods[0]["time_periods"] == [
        {"start_seconds": 81000, "end_seconds": 86400},
        {"start_seconds": 0, "end_seconds": 9000},
    ]


def test_charge_now_limits():
    with pytest.raises(ValueError, match="hours must be"):
        s.charge_now_window(datetime(2026, 1, 1), 0)
    with pytest.raises(ValueError, match="hours must be"):
        s.charge_now_window(datetime(2026, 1, 1), 24)


def test_desired_modes():
    reg = s.window(time(1), time(5))
    now, _ = s.charge_now_window(datetime(2026, 12, 17, 15, 0), 4)
    assert s.desired("scheduled", reg, None) == (True, reg)
    assert s.desired("always", reg, None) == (False, reg)
    assert s.desired("charge_now", reg, now) == (True, reg + now)
    with pytest.raises(ValueError, match="needs a window"):
        s.desired("charge_now", reg, None)
    with pytest.raises(ValueError, match="unknown mode"):
        s.desired("bogus", reg, None)


def test_payload_and_errors():
    p = s.build_payload(
        din="1A",
        enable_schedule=True,
        day_time_periods=s.window(time(1), time(5)),
        time_zone_id="Europe/Prague",
        utc_offset_seconds=3600,
    )
    req = p["command_properties"]["message"]["wc"]["configure_charge_schedule_request"]
    assert p["command_type"] == "grpc_command"
    assert p["command_properties"]["identifier_type"] == 4
    assert p["command_properties"]["target_id"] == "1A"
    assert req["config"]["enable_schedule"] is True
    assert req["time_zone"]["time_zone_info"]["transitions"][0]["local_time_utc_offset"] == 3600
    with pytest.raises(ValueError, match="must not be empty"):
        s.build_payload(din="1A", enable_schedule=False, day_time_periods=[], time_zone_id="UTC", utc_offset_seconds=0)
    assert s.response_error({"response": {"a": [{"ConfigureChargeScheduleResponse": {"error": 1}}]}}) == 1
    assert s.response_error({"response": {}}) is None
