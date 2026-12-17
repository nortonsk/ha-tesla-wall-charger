"""Config flow: discovery, manual path, errors, already configured, reconfigure."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.tesla_wall_charger.api import WallChargerError
from custom_components.tesla_wall_charger.const import CONF_DINS, CONF_ENERGY_SITE_ID, CONF_SITE_NAME, DOMAIN

from .conftest import DIN, DIN2, SITE_ID, setup_integration


async def test_abort_without_tesla_fleet(hass: HomeAssistant, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "tesla_fleet_missing"


async def test_discovery(hass: HomeAssistant, fleet_entry, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ENERGY_SITE_ID: str(SITE_ID)})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "wall_connectors"
    mock_api["wall_connectors"].assert_awaited_once_with(SITE_ID)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_DINS: []})
    assert result["errors"] == {"base": "no_dins"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_DINS: [DIN2]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"] == {CONF_ENERGY_SITE_ID: SITE_ID, CONF_SITE_NAME: "Home", CONF_DINS: [DIN2]}
    assert result["result"].unique_id == str(SITE_ID)


async def test_discovery_wall_connector_errors(hass: HomeAssistant, fleet_entry, mock_api) -> None:
    mock_api["wall_connectors"].side_effect = WallChargerError("cannot_connect", error="boom")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ENERGY_SITE_ID: str(SITE_ID)})
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "cannot_connect"}

    mock_api["wall_connectors"].side_effect = None
    mock_api["wall_connectors"].return_value = []
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ENERGY_SITE_ID: str(SITE_ID)})
    assert result["errors"] == {"base": "no_wall_connectors"}


async def test_manual_when_api_fails(hass: HomeAssistant, fleet_entry, mock_api) -> None:
    mock_api["energy_sites"].side_effect = WallChargerError("forbidden")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ENERGY_SITE_ID: SITE_ID, CONF_DINS: " , "}
    )
    assert result["errors"] == {"base": "no_dins"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_ENERGY_SITE_ID: SITE_ID, CONF_DINS: f"{DIN}, {DIN2},{DIN}", CONF_SITE_NAME: " Cottage "},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Cottage"
    assert result["data"] == {CONF_ENERGY_SITE_ID: SITE_ID, CONF_SITE_NAME: "Cottage", CONF_DINS: [DIN, DIN2]}


async def test_manual_when_no_sites(hass: HomeAssistant, fleet_entry, mock_api) -> None:
    mock_api["energy_sites"].return_value = []
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "manual"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ENERGY_SITE_ID: 42, CONF_DINS: DIN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "42"


async def test_already_configured(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_ENERGY_SITE_ID: str(SITE_ID)})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_manual_already_configured(hass: HomeAssistant, fleet_entry, config_entry, mock_api) -> None:
    mock_api["energy_sites"].return_value = []
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ENERGY_SITE_ID: SITE_ID, CONF_DINS: DIN}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_from_list(hass: HomeAssistant, fleet_entry, config_entry: MockConfigEntry, mock_api) -> None:
    await setup_integration(hass, config_entry)
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_DINS: []})
    assert result["errors"] == {"base": "no_dins"}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_DINS: [DIN, DIN2]})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_DINS] == [DIN, DIN2]
    await hass.async_block_till_done()
    assert config_entry.runtime_data.dins == [DIN, DIN2]  # reloaded


async def test_reconfigure_text_fallback(
    hass: HomeAssistant, fleet_entry, config_entry: MockConfigEntry, mock_api
) -> None:
    await setup_integration(hass, config_entry)
    mock_api["wall_connectors"].side_effect = WallChargerError("cannot_connect", error="down")
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_DINS: f"{DIN2}"})
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_DINS] == [DIN2]
    await hass.async_block_till_done()
