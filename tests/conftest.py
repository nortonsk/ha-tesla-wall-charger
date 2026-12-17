"""Fixtures: a loaded tesla_fleet entry (token source) and a mocked Fleet API."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tesla_wall_charger.const import CONF_DINS, CONF_ENERGY_SITE_ID, CONF_SITE_NAME, DOMAIN

SITE_ID = 1234567890123
DIN = "1234567-00-A--TG1234567890AB"
DIN2 = "1234567-00-A--TG1234567890CD"
SITES = [{"energy_site_id": SITE_ID, "site_name": "Home"}]
WALL_CONNECTORS = [{"din": DIN, "name": "Garage"}, {"din": DIN2, "name": "Drive"}]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(hass: HomeAssistant, enable_custom_integrations: None) -> None:
    """Load custom_components/ in every test; mark the tesla_fleet dependency as set up (its library is not
    installed in the test environment, and its entries are mocked)."""
    hass.config.components.add("tesla_fleet")


@pytest.fixture
def fleet_entry(hass: HomeAssistant) -> Generator[MockConfigEntry]:
    """A loaded tesla_fleet entry; the tesla_fleet component itself is marked as set up (not imported)."""
    entry = MockConfigEntry(domain="tesla_fleet", title="Tesla Fleet", state=ConfigEntryState.LOADED)
    entry.add_to_hass(hass)
    yield entry
    entry.mock_state(hass, ConfigEntryState.NOT_LOADED)  # nothing to unload at teardown


@pytest.fixture
def config_entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Home",
        unique_id=str(SITE_ID),
        data={CONF_ENERGY_SITE_ID: SITE_ID, CONF_SITE_NAME: "Home", CONF_DINS: [DIN]},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def mock_api() -> Generator[dict[str, AsyncMock]]:
    """FleetApi methods, patched on the class (config flow and manager share it)."""
    base = "custom_components.tesla_wall_charger.api.FleetApi"
    with (
        patch(f"{base}.energy_sites", AsyncMock(return_value=SITES)) as sites,
        patch(f"{base}.wall_connectors", AsyncMock(return_value=WALL_CONNECTORS)) as wcs,
        patch(f"{base}.configure_schedule", AsyncMock(return_value={"response": {}})) as configure,
    ):
        yield {"energy_sites": sites, "wall_connectors": wcs, "configure_schedule": configure}


async def setup_integration(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
