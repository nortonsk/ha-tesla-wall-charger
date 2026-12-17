"""Pure schedule logic for the Wall Connector (no Home Assistant imports, unit-tested).

A Wall Connector Gen 3 schedule is a list of ``day_time_periods``: ``{"day_bitmask": int, "time_periods":
[{"start_seconds": int, "end_seconds": int}]}`` with seconds since local midnight, in the time zone sent with the
command. The connector refuses an empty list, even when the schedule is disabled.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta

ALL_DAYS = 127
DAY = 86400


def seconds(t: time) -> int:
    return t.hour * 3600 + t.minute * 60 + t.second


def window(start: time, end: time, day_bitmask: int = ALL_DAYS) -> list[dict]:
    """A daily window start -> end; a window across midnight becomes two periods (start -> 24:00, 00:00 -> end)."""
    s, e = seconds(start), seconds(end)
    if s == e:
        raise ValueError("start and end must differ")
    if s < e:
        periods = [{"start_seconds": s, "end_seconds": e}]
    else:
        periods = [{"start_seconds": s, "end_seconds": DAY}]
        if e > 0:
            periods.append({"start_seconds": 0, "end_seconds": e})
    return [{"day_bitmask": day_bitmask, "time_periods": periods}]


def charge_now_window(now: datetime, hours: float) -> tuple[list[dict], datetime]:
    """Periods covering local `now` -> `now + hours` (max 23 h, so the daily repetition never overlaps itself) and
    the end time. The temporary window is applied every day until it is reverted - the integration reverts it at
    the end time."""
    if not 0 < hours <= 23:
        raise ValueError("hours must be > 0 and <= 23")
    until = now + timedelta(hours=hours)
    start = now.replace(second=0, microsecond=0).time()
    end = until.replace(second=0, microsecond=0).time()
    if seconds(start) == seconds(end):
        end = (until + timedelta(minutes=1)).time()
    return window(start, end), until


def merge(*schedules: list[dict]) -> list[dict]:
    """Concatenate schedules (the connector allows several day_time_periods entries)."""
    out: list[dict] = []
    for s in schedules:
        out.extend(s)
    return out


def build_payload(
    *, din: str, enable_schedule: bool, day_time_periods: list[dict], time_zone_id: str, utc_offset_seconds: int
) -> dict:
    """Body of the Fleet API energy-site command `wc.configure_charge_schedule_request` (grpc_command), as sent by
    the Tesla app; identifier_type 4 = WALL_CONNECTOR_DIN. Periods are read in `time_zone_id`."""
    if not day_time_periods:
        raise ValueError("day_time_periods must not be empty (the connector refuses it)")
    return {
        "command_type": "grpc_command",
        "command_properties": {
            "message": {
                "wc": {
                    "configure_charge_schedule_request": {
                        "config": {
                            "schedule": {"day_time_periods": day_time_periods},
                            "delay": {"max_delay_seconds": 0},
                            "enable_schedule": enable_schedule,
                        },
                        "time_zone": {
                            "time_zone_id": time_zone_id,
                            "time_zone_info": {
                                "transitions": [
                                    {
                                        "local_time_utc_offset": utc_offset_seconds,
                                        "timestamp": {"nanos": 0, "seconds": 0},
                                    }
                                ]
                            },
                        },
                    }
                }
            },
            "identifier_type": 4,
            "target_id": din,
        },
    }


def response_error(data) -> int | None:
    """Error code of ConfigureChargeScheduleResponse anywhere in the Fleet API answer (NONE = 1), None if absent."""
    if isinstance(data, dict):
        for k, v in data.items():
            if k == "ConfigureChargeScheduleResponse" and isinstance(v, dict):
                code = v.get("error")
                return code if isinstance(code, int) else None
            found = response_error(v)
            if found is not None:
                return found
    elif isinstance(data, list):
        for v in data:
            found = response_error(v)
            if found is not None:
                return found
    return None


ERRORS = {0: "INVALID", 1: "NONE", 2: "NO_INTERNET", 3: "NON_VOLATILE_DATA_READ_WRITE_FAIL", 4: "INTERNAL"}


def desired(mode: str, regular: list[dict], charge_now: list[dict] | None) -> tuple[bool, list[dict]]:
    """(enable_schedule, day_time_periods) for a mode: scheduled = only the regular window; always = schedule off
    (the regular window is still sent - the list must not be empty); charge_now = regular window + temporary window."""
    if mode == "always":
        return False, regular
    if mode == "charge_now":
        if not charge_now:
            raise ValueError("charge_now needs a window")
        return True, merge(regular, charge_now)
    if mode == "scheduled":
        return True, regular
    raise ValueError(f"unknown mode {mode}")
