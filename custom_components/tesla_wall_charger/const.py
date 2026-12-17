"""Constants of the Tesla Wall Charger integration."""

from datetime import timedelta

DOMAIN = "tesla_wall_charger"
TESLA_FLEET_DOMAIN = "tesla_fleet"

CONF_ENERGY_SITE_ID = "energy_site_id"
CONF_SITE_NAME = "site_name"
CONF_DINS = "wall_connector_dins"

MODE_SCHEDULED = "scheduled"
MODE_ALWAYS = "always"
MODE_CHARGE_NOW = "charge_now"
MODES = [MODE_SCHEDULED, MODE_ALWAYS, MODE_CHARGE_NOW]

DEFAULT_START = "22:00"
DEFAULT_END = "06:00"
DEFAULT_CHARGE_NOW_HOURS = 4.0

REGION_BASE_URLS = {
    "na": "https://fleet-api.prd.na.vn.cloud.tesla.com",
    "eu": "https://fleet-api.prd.eu.vn.cloud.tesla.com",
    "cn": "https://fleet-api.prd.cn.vn.cloud.tesla.cn",
}
DEFAULT_REGION = "eu"
REQUEST_TIMEOUT = 30
USER_AGENT = "ha-tesla-wall-charger"
STORAGE_VERSION = 1
RETRY_REVERT = timedelta(minutes=5)

SERVICE_CHARGE_NOW = "charge_now"
SERVICE_CANCEL_CHARGE_NOW = "cancel_charge_now"
SERVICE_APPLY = "apply_schedule"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_HOURS = "hours"
