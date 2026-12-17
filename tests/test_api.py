"""Fleet API client: region, request errors (translated), command result checks."""

from __future__ import annotations

from unittest.mock import patch

import jwt
import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.tesla_wall_charger.api import FleetApi, WallChargerError, async_access_token, base_url
from custom_components.tesla_wall_charger.const import REGION_BASE_URLS

from .conftest import DIN, SITE_ID

NA_TOKEN = jwt.encode({"ou_code": "NA"}, "a-test-only-hmac-key-of-32-bytes-or-more", algorithm="HS256")
EU = REGION_BASE_URLS["eu"]


@pytest.fixture
def token():
    with patch("custom_components.tesla_wall_charger.api.async_access_token", return_value="not-a-jwt") as tok:
        yield tok


def test_base_url() -> None:
    assert base_url(NA_TOKEN) == REGION_BASE_URLS["na"]
    assert base_url("garbage") == EU


async def test_access_token_without_tesla_fleet(hass: HomeAssistant) -> None:
    with pytest.raises(WallChargerError) as exc:
        await async_access_token(hass)
    assert exc.value.translation_key == "tesla_fleet_missing"


async def test_discovery_calls(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, token) -> None:
    aioclient_mock.get(
        f"{EU}/api/1/products",
        json={"response": [{"energy_site_id": SITE_ID, "site_name": "Home"}, {"id": 1, "vin": "X"}]},
    )
    aioclient_mock.get(
        f"{EU}/api/1/energy_sites/{SITE_ID}/site_info",
        json={"response": {"components": {"wall_connectors": [{"din": DIN, "part_name": "Gen 3"}, {"din": ""}]}}},
    )
    api = FleetApi(hass)
    assert await api.energy_sites() == [{"energy_site_id": SITE_ID, "site_name": "Home"}]
    assert await api.wall_connectors(SITE_ID) == [{"din": DIN, "name": "Gen 3"}]
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == "Bearer not-a-jwt"


@pytest.mark.parametrize(("status", "key"), [(401, "token_rejected"), (403, "forbidden"), (500, "api_error")])
async def test_http_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, token, status, key) -> None:
    aioclient_mock.get(f"{EU}/api/1/products", status=status, text="nope")
    with pytest.raises(WallChargerError) as exc:
        await FleetApi(hass).energy_sites()
    assert exc.value.translation_key == key


async def test_unreachable(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, token) -> None:
    aioclient_mock.get(f"{EU}/api/1/products", exc=TimeoutError())
    with pytest.raises(WallChargerError) as exc:
        await FleetApi(hass).energy_sites()
    assert exc.value.translation_key == "cannot_connect"


async def test_configure_schedule(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, token) -> None:
    url = f"{EU}/api/1/energy_sites/{SITE_ID}/command"
    periods = [{"day_bitmask": 127, "time_periods": [{"start_seconds": 0, "end_seconds": 3600}]}]
    ok = {"response": {"code": 0, "ConfigureChargeScheduleResponse": {"error": 1}}}
    aioclient_mock.post(url, json=ok)
    assert await FleetApi(hass).configure_schedule(SITE_ID, DIN, True, periods) == ok
    body = aioclient_mock.mock_calls[0][2]
    assert body["command_properties"]["target_id"] == DIN

    aioclient_mock.clear_requests()
    aioclient_mock.post(url, json={"response": {"code": 4}})
    with pytest.raises(WallChargerError) as exc:
        await FleetApi(hass).configure_schedule(SITE_ID, DIN, True, periods)
    assert exc.value.translation_key == "command_refused"

    aioclient_mock.clear_requests()
    aioclient_mock.post(url, json={"response": {"code": 0, "ConfigureChargeScheduleResponse": {"error": 4}}})
    with pytest.raises(WallChargerError) as exc:
        await FleetApi(hass).configure_schedule(SITE_ID, DIN, True, periods)
    assert exc.value.translation_key == "connector_refused"
    assert exc.value.translation_placeholders == {"din": DIN, "error": "INTERNAL"}
