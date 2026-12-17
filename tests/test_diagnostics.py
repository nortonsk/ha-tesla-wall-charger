"""Diagnostics redact the site and the DINs partly."""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.tesla_wall_charger.diagnostics import async_get_config_entry_diagnostics, partial

from .conftest import DIN, SITE_ID, setup_integration


async def test_diagnostics(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    config_entry.runtime_data.last_result = f"error: Wall Connector {DIN} refused the schedule: INTERNAL"
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = str(diag)
    assert DIN not in text
    assert str(SITE_ID) not in text
    assert "Home" not in text
    assert diag["entry"]["data"]["wall_connector_dins"] == [partial(DIN)]
    assert partial(DIN).endswith(DIN[-4:])
    assert diag["state"]["mode"] == "scheduled"
    assert diag["state"]["available"] is True
    assert diag["tesla_fleet_entries"] == ["loaded"]
    assert partial("123") == "**REDACTED**"
