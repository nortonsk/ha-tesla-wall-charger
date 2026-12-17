# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [semantic versioning](https://semver.org/)
(0.x: early, breaking changes possible).

## [Unreleased]

## [0.1.0] - unreleased (early beta)

First version of this fork (based on [TheBarnHome/tesla-wc3-scheduller](https://github.com/TheBarnHome/tesla-wc3-scheduller), MIT).

### Added

- Domain `tesla_wall_charger`; config flow that lists energy sites and Wall Connectors from the Fleet API, with manual
  site id + DIN entry as fallback; reconfigure step to change the selected Wall Connectors.
- OAuth token borrowed from the official `tesla_fleet` integration (scope `energy_cmds`), never stored.
- Entities per site: charging mode (`scheduled` / `always` / `charge_now`), charge now / cancel buttons, schedule start
  and end, charge-now duration, charge-now-until and last-command sensors.
- Charge now with automatic revert to the previous mode, also after a restart; failed reverts are retried every
  5 minutes and keep the charge-now state visible. The revert is scheduled even when the charge-now write fails.
- Actions `charge_now`, `cancel_charge_now`, `apply_schedule`, registered once in `async_setup`.
- Translated errors (`exceptions` in strings, English + Czech), `icons.json`, typed `runtime_data`,
  `PARALLEL_UPDATES`, entity availability tied to the Tesla Fleet integration, diagnostics with masked site id/DINs,
  stored state removed with the config entry.
- Tests (pytest-homeassistant-custom-component, mocked Fleet API), ruff, CI (hassfest, HACS, lint, tests) and a release
  workflow that attaches `tesla_wall_charger.zip` for HACS.
