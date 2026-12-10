# NaturePath documentation

This index describes the released implementation. Follow the canonical source
for each topic instead of copying its detailed contract into another page.

**Project entry points:** [repository README](../README.md) ·
[GitHub Wiki](https://github.com/KevinSaurel/NaturePath/wiki) ·
[GitHub Project](https://github.com/users/KevinSaurel/projects/2) ·
[GitHub issues](https://github.com/KevinSaurel/NaturePath/issues)

## Product and academic scope

- [Original challenge text](challenge.md) and [source proposal PDF](challengeIoT_groupXX-1.pdf)
- [MVP requirements and evaluation scope](requirements.md)
- [Historical implementation roadmap](roadmap.md). GitHub Issues and the
  Project board are authoritative for current planning and status.

## Architecture and decisions

- [As-built architecture, module boundaries and design decisions](architecture.md)
- [Code layout and runtime entry points](../README.md#implementation)
- [Hardware inventory, exact configured wiring and physical limits](hardware.md)

## Setup and operation

- [Station installation, simulation, configuration, REST API, database,
  launchers, restart and troubleshooting](storage-api.md)
- [Periodic acquisition, ownership lock, telemetry contract and shutdown](acquisition.md)
- [Hardware calibration workbench and capture procedure](calibration.md)
- [Optional MQTT telemetry and subscriber](mqtt.md)
- [Open-Meteo environmental fallback](weather.md)
- [Automated test suite](../tests/README.md)

There is no committed `systemd` service unit. Use the documented foreground
commands or the Raspberry Pi launchers; do not assume automatic boot or service
supervision.

## Technical reference

- [LTCI scoring, profile constraints, freshness and limitations](trail-condition-index.md)
- [Station REST and SQLite contracts](storage-api.md#json-contract)
- [Recent analytics](storage-api.md#recent-analytics) and [system health](storage-api.md#system-health)
- [Weather REST contract](weather.md#rest-contract-for-the-dashboard-analytics-and-openapi)
- [MQTT payload and delivery behaviour](mqtt.md)
- [Calibration export and profile format](calibration.md#records-profiles-and-exports)

There is no published OpenAPI specification in this release. The versioned REST
contract is documented in the station and weather guides; OpenAPI work is tracked
by [issue #15](https://github.com/KevinSaurel/NaturePath/issues/15).

## Evidence and limitations

- [Real calibration analysis and decision limits](calibration-results-2026-11-29.md)
- [NP-07 original captures, profile, readings and operator clarifications](evidence/np-07/analysis.json)
- [NP-08 Raspberry Pi acquisition JSON Lines](evidence/np-08/pi-run.jsonl)
- [NP-09 classifier captures and versioned replays](evidence/np-09/README.md)
- [NP-10 persistence and API physical validation](evidence/np-10/README.md)
- [NP-12 feedback validation](evidence/np-12/validation.md)
- [NP-16 environmental fallback validation](evidence/np-16/README.md)
- [NP-17 MQTT validation](evidence/np-17/README.md)
- [NP-18 Raspberry Pi health, analytics and failure recovery](evidence/np-18/README.md)
- [NP-23 recorded trail and visitor feedback validation](evidence/np-23/README.md)

Operator-confirmed results are identified as such in each report. Automated
simulation, source review and physical observations are distinct kinds of
evidence. The [calibration report](calibration-results-2026-11-29.md) explains
why the thresholds are experimental and why the saved observations do not prove
independent reproducibility or field accuracy.

## Internal agent documentation

- [Agent instructions](../AGENTS.md)
- [Current handoff context](agent-context.md)
- [Chronological agent log](agent-log.md)
- [Historical session notes](sessions/)

These records support repository maintenance; they are not user-facing runtime
instructions or a substitute for the issue tracker.

## GitHub Wiki source pages

The [Wiki](https://github.com/KevinSaurel/NaturePath/wiki) is enabled but has not
yet been initialized. Its prepared source pages are in [`docs/wiki/`](wiki/Home.md);
verify publication before treating the Wiki itself as available.
