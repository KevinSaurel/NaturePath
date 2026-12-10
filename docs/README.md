# NaturePath documentation

[Repository README](../README.md) ·
[GitHub Project](https://github.com/users/KevinSaurel/projects/2) ·
[GitHub Issues](https://github.com/KevinSaurel/NaturePath/issues) ·
[GitHub Wiki](https://github.com/KevinSaurel/NaturePath/wiki)

## Guides

- [Development](guides/development.md) — Install, configure and run the station in simulation or on a prepared Raspberry Pi.
- [Calibration workbench](calibration.md) — Capture labelled readings, export observations and build a profile.
- [Five-point demonstration](storage-api.md#demonstration-workflow) — Record illustrative trail points and check visitor feedback.
- [MQTT telemetry](mqtt.md) — Configure a local broker and inspect published cycles.

## Architecture

- [System architecture](architecture.md) — Data flow, Python module responsibilities and runtime entry points.
- [Hardware](hardware.md) — Grove components, configured wiring and physical feedback.

## Technical Reference

- [Station REST and SQLite](storage-api.md) — Storage, retention, route behavior, health, analytics and recorded trail capture.
- [OpenAPI specification](../openapi.yaml) — Schemas and examples for the station REST API. The running station serves Swagger UI at `/docs`.
- [Acquisition](acquisition.md) — Sample structure, timestamps, quality and hardware ownership.
- [Trail condition indices](trail-condition-index.md) — Local scoring, recorded trail aggregation and interpretation limits.
- [Open-Meteo fallback](weather.md) — Coordinates, caching, field provenance and failure behavior.

## Project and Requirements

- [Challenge proposal](challenge.md) and [submitted PDF](challengeIoT_groupXX-1.pdf) — Original problem, target users and planned scope.
- [MVP requirements](requirements.md) — As-built scope, traceability and evaluation limits.
- [Issue #22](https://github.com/KevinSaurel/NaturePath/issues/22) — Final assessment, release, submission and demonstration criteria.
- [Historical roadmap](roadmap.md) — Implementation increments and their relationship to the official milestones.

## Validation and Evidence

- [Automated tests](../tests/README.md) — Test commands, prerequisites and coverage.
- [Calibration analysis](calibration-results-2026-11-29.md) — Experimental thresholds, original [captures and profile](evidence/np-07/analysis.json), and measurement limits.
- [Acquisition capture](evidence/np-08/pi-run.jsonl) and [classifier replay](evidence/np-09/README.md) — Raspberry Pi readings and offline evaluation.
- [Persistence and API](evidence/np-10/README.md) and [REST contract](evidence/np-15/README.md) — Operator-reported Pi observations and simulation-based HTTP checks, respectively.
- [Visitor feedback](evidence/np-12/validation.md) and [recorded trail](evidence/np-23/README.md) — Button, actuator and five-point workflow checks.
- [Weather fallback](evidence/np-16/README.md), [MQTT](evidence/np-17/README.md) and [health and analytics](evidence/np-18/README.md) — Integration and recovery observations.

The reports identify software checks, operator observations and outstanding
reproduction work. The prototype's experimental indices give environmental
guidance. See the [interpretation limits](trail-condition-index.md#data-quality-and-interpretation-limits).

## Repository Maintenance

- [GitHub workflow](git-setup.md#current-issue-and-project-workflow) — Issue, Project and branch coordination.
- [Wiki source pages](wiki/Home.md) — Versioned copies of the release guides. Wiki publication could not be verified.
- [Agent context](agent-context.md), [log](agent-log.md) and [historical sessions](sessions/) — Internal handoff and decision records.
