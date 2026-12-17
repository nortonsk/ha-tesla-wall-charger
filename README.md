# Tesla Wall Charger for Home Assistant

> **Early beta (0.1.0).** A new project: the command payload comes from upstream and the integration is covered by
> tests with a mocked Fleet API, but it has not been proven against many live Wall Connectors yet. Expect rough edges
> and breaking changes before 1.0; please report problems with the *Last command* text and the diagnostics download.

Control the **charge schedule of a Tesla Wall Connector Gen 3** from Home Assistant: keep charging blocked outside a
schedule, allow it always, or **"Charge now"** for a few hours (default 4 h) – reverted automatically.

The built-in `tesla_wall_connector` integration only reads the local API (read-only), and the car-side integrations
(Tessie, Tesla Fleet, Teslemetry) cannot change a schedule that lives **on the Wall Connector**. This integration sends
the same Fleet API energy-site command the Tesla app uses, `wc.configure_charge_schedule_request`, with the OAuth token of
the official **Tesla Fleet** integration (nothing stored here).

Based on [TheBarnHome/tesla-wc3-scheduller](https://github.com/TheBarnHome/tesla-wc3-scheduller) (MIT) – thanks for the
payload and the field test of the time-zone handling.

## Entities (one device per energy site)

| Entity | What |
|---|---|
| `select` **Charging mode** | `scheduled` (only in the schedule window), `always` (schedule off), `charge_now` |
| `button` **Charge now** / **Cancel charge now** | temporary window from now for *Charge now duration*, then back to the previous mode |
| `time` **Schedule start** / **Schedule end** | the regular window (local time; across midnight is fine) |
| `number` **Charge now duration** | hours, 0.5–23 (default 4) |
| `sensor` **Charge now until**, **Last command** | end of the temporary window; result of the last write (error text on failure) |

Actions: `tesla_wall_charger.charge_now` (`hours` optional), `cancel_charge_now`, `apply_schedule` – each with an
optional `config_entry_id` (default: every configured site). Errors are shown as translated messages (English, Czech).

The entities are **unavailable while the Tesla Fleet integration is not loaded** (it provides the token). A pending
charge-now revert still runs and is retried until it succeeds.

**Change the Wall Connectors later:** Settings → Devices & services → Tesla Wall Charger → ⋮ → *Reconfigure*.

**Diagnostics:** the device page offers *Download diagnostics* (mode, window, last result, Tesla Fleet state); the energy
site id and DINs are masked except for their last 4 characters.

**The Fleet API cannot read a schedule back**, so this integration is the source of truth: every change is written to all
selected Wall Connectors of the site and stored in Home Assistant. After installing, set mode + window once (or call
`apply_schedule`) so the connector matches. A charge-now that ends while Home Assistant is down is reverted at start-up;
a failed revert (connector offline) is retried every 5 minutes.

## Requirements: Tesla Fleet API app + the official Tesla Fleet integration

1. **Tesla developer account** – <https://developer.tesla.com> → create an application:
   - allowed **redirect URI** `https://my.home-assistant.io/redirect/oauth`; allowed origin = your domain.
   - **Scopes:** *Energy product information* (`energy_device_data`) and **Energy product commands** (`energy_cmds`),
     plus *Profile* and `offline_access` (vehicle scopes only if you also want the cars in Tesla Fleet).
   - Note the **Client ID** and **Client Secret**. Fleet API usage is billed per request with a monthly free credit –
     schedule commands are a few requests a day.
2. **Public key on your domain** (Tesla requires it for the partner registration of the app):
   `https://<your-domain>/.well-known/appspecific/com.tesla.3p.public-key.pem` (EC prime256v1 public key). See the
   [Tesla Fleet integration docs](https://www.home-assistant.io/integrations/tesla_fleet/).
3. **Home Assistant:** Settings → Devices & services → *Application credentials* → add **Tesla Fleet** (Client ID +
   Secret) → add the **Tesla Fleet** integration → log in at Tesla and **grant the energy commands permission**.
4. Install this integration (HACS custom repository `https://github.com/nortonsk/ha-tesla-wall-charger`, category
   *Integration*, or copy `custom_components/tesla_wall_charger` – or unzip `tesla_wall_charger.zip` from a release
   into `custom_components/tesla_wall_charger`), restart, add **Tesla Wall Charger**, pick the site and the Wall
   Connector(s). Home Assistant 2025.6 or newer.

## Removal

Settings → Devices & services → Tesla Wall Charger → ⋮ → *Delete* (the stored schedule state is deleted with it), then
remove the files or uninstall in HACS. The last schedule stays on the Wall Connector – set mode `always` first if you
want charging unrestricted afterwards.

## Example dashboard card

```yaml
type: entities
title: Wall Connector
entities:
  - select.wall_charger_home_charging_mode
  - button.wall_charger_home_charge_now
  - sensor.wall_charger_home_charge_now_until
  - time.wall_charger_home_schedule_start
  - time.wall_charger_home_schedule_end
  - number.wall_charger_home_charge_now_duration
  - sensor.wall_charger_home_last_command
```

## How it works

`POST /api/1/energy_sites/{id}/command` with `command_type: grpc_command` and
`message.wc.configure_charge_schedule_request` (`config.schedule.day_time_periods`, `config.enable_schedule`,
`time_zone`), `identifier_type: 4` (Wall Connector DIN), `target_id: <DIN>`. Periods are seconds since local midnight in
Home Assistant's time zone (current UTC offset). A window across midnight is sent as two periods. The connector rejects an
empty period list, so the regular window is always sent (with `enable_schedule: false` in mode `always`). The answer's
`ConfigureChargeScheduleResponse.error` must be `NONE` (1), otherwise the command counts as failed.

## Development

```sh
python3.14 -m venv .venv && .venv/bin/pip install -r requirements_test.txt
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python -m pytest
```

`tests/test_schedule.py` covers the pure schedule logic (`schedule.py`, no Home Assistant imports); the other tests use
[pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component) with a
mocked Fleet API (config flow, reconfigure, setup, actions, charge now → revert, retries, diagnostics). CI runs
hassfest, HACS validation, ruff and the tests. Publishing a GitHub release attaches `tesla_wall_charger.zip` (the
manifest version is set from the tag), which HACS installs (`zip_release` in `hacs.json`).

The structure follows Home Assistant's
[integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/) where it fits a
custom integration: actions registered in `async_setup`, translated exceptions, `icons.json`, typed `runtime_data`,
`PARALLEL_UPDATES`, diagnostics, a reconfigure flow and entity availability.

## Status

**0.1.0 – early beta** (2026-12). See [CHANGELOG.md](CHANGELOG.md). Written from the upstream payload; not yet verified
against a live connector by this fork – open an issue with the *Last command* text (and diagnostics) if a write fails.
