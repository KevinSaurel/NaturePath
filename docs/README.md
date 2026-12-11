# NaturePath documentation

[Repository README](../README.md) ·
[GitHub Project](https://github.com/users/KevinSaurel/projects/2) ·
[GitHub Issues](https://github.com/KevinSaurel/NaturePath/issues) ·
[GitHub Wiki](https://github.com/KevinSaurel/NaturePath/wiki)

## Guides

- [Development](guides/development.md) — Install, configure and run the station manually, under systemd or in simulation.
- [Calibration workbench](guides/calibration.md) — Capture labelled readings, export observations and build a profile.
- [Five-point demonstration](reference/storage-api.md#demonstration-workflow) — Record illustrative trail points and check visitor feedback.
- [MQTT telemetry](guides/mqtt.md) — Configure a local broker and inspect published cycles.

## Architecture

- [System architecture](architecture/architecture.md) — Data flow, Python module responsibilities and runtime entry points.
- [Hardware](architecture/hardware.md) — Grove components, configured wiring and physical feedback.

## Technical Reference

- [Station REST and SQLite](reference/storage-api.md) — Storage, retention, route behavior, health, analytics and recorded trail capture.
- [OpenAPI specification](../openapi.yaml) — Schemas and examples for the station REST API. The running station serves Swagger UI at `/docs`.
- [Acquisition](reference/acquisition.md) — Sample structure, timestamps, quality and hardware ownership.
- [Trail condition indices](reference/trail-condition-index.md) — Local scoring, recorded trail aggregation and interpretation limits.
- [Open-Meteo fallback](reference/weather.md) — Coordinates, caching, field provenance and failure behavior.

## Project and Requirements

- [Challenge proposal](project/challenge.md) and [submitted PDF](project/challengeIoT_groupXX-1.pdf) — Original problem, target users and planned scope.
- [MVP requirements](project/requirements.md) — As-built scope, traceability and evaluation limits.
- [Issue #22](https://github.com/KevinSaurel/NaturePath/issues/22) — Final assessment, release, submission and demonstration criteria.
- [Historical roadmap](project/roadmap.md) and [initial backlog](project/backlog.md) — Original planning and its relationship to the official milestones.

## Validation and Evidence

- [Final MVP integration (NP-14)](evidence/np-14/README.md) — Operator-confirmed integrated hardware validation.
- [Autonomous deployment (NP-19)](evidence/np-19/README.md) — systemd startup, logs, restart and reboot evidence.

- [Automated tests](../tests/README.md) — Test commands, prerequisites and coverage.
- [Calibration analysis](evidence/np-07/calibration-results-2026-11-29.md) — Experimental thresholds, original [captures and profile](evidence/np-07/analysis.json), and measurement limits.
- [Acquisition capture](evidence/np-08/pi-run.jsonl) and [classifier replay](evidence/np-09/README.md) — Raspberry Pi readings and offline evaluation.
- [Persistence and API](evidence/np-10/README.md) and [REST contract](evidence/np-15/README.md) — Operator-reported Pi observations and simulation-based HTTP checks, respectively.
- [Visitor feedback](evidence/np-12/validation.md) and [recorded trail](evidence/np-23/README.md) — Button, actuator and five-point workflow checks.
- [NP-21 backoffice](evidence/np-21/README.md) — Firefox screenshots and simulation validation of the three views.
- [Weather fallback](evidence/np-16/README.md), [MQTT](evidence/np-17/README.md) and [health and analytics](evidence/np-18/README.md) — Integration and recovery observations.

The reports identify software checks, operator observations and outstanding
reproduction work. The prototype's experimental indices give environmental
guidance. See the [interpretation limits](reference/trail-condition-index.md#data-quality-and-interpretation-limits).

## Repository Maintenance

- [GitHub workflow](guides/git-setup.md#current-issue-and-project-workflow) — Issue, Project and branch coordination.
- [Wiki source pages](wiki/Home.md) — Versioned source pages for the separately published GitHub Wiki.
- [Agent context](agent-context.md), [log](agent-log.md) and [historical sessions](sessions/) — Internal handoff and decision records.
