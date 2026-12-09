# Implemented architecture and decisions

NaturePath is a single-station Raspberry Pi application. The collector owns
hardware access, acquisition, classification, local visitor feedback and SQLite
writes. Flask reads persisted cycles and serves the monitoring interface and
versioned REST API. Optional MQTT publishing runs beside the collector; weather
fallback is resolved by the API from fresh local sensor readings and Open-Meteo.

```text
Grove sensors and actuators
          |
          v
hardware adapter -> acquisition -> LTCI classification -> SQLite history
          |                 |                 |                  |
          +-> button/LCD/LED/buzzer           +-> best-effort MQTT  +-> Flask API/dashboard
```

## Runtime boundaries

| Component | Implemented responsibility | Canonical detail |
| --- | --- | --- |
| `hardware.py` | Grove sensor and actuator access; one shared device instance | [Hardware and wiring](hardware.md) |
| `acquisition.py`, `sample.py`, `ownership.py` | Periodic samples, v1 JSON contract and cross-process hardware lease | [Acquisition](acquisition.md) |
| `classification.py` | Stateless experimental LTCI evaluation with explicit profile, time and quality reasons | [LTCI reference](trail-condition-index.md) |
| `feedback.py` | Debounced visitor button, bounded outputs and live/recorded condition display | [Hardware feedback](hardware.md#on-demand-visitor-feedback) |
| `collector.py`, `storage.py` | Single acquisition process, SQLite persistence, retention and recorded-trail API data | [Station and storage guide](storage-api.md) |
| `api.py`, `templates/`, `static/` | Read-only monitoring API, dashboard and weather endpoint | [REST contract](storage-api.md#json-contract) |
| `weather.py` | Per-field Open-Meteo fallback for missing or stale ambient values | [Weather contract](weather.md) |
| `mqtt.py` | Optional asynchronous best-effort publication of station cycles | [MQTT guide](mqtt.md) |
| `calibration.py`, `calibration_evidence.py` | Separate operator workbench and offline evidence exporter | [Calibration guide](calibration.md) |
| `trail.py` | Backend aggregation for five sequentially recorded logical points | [Recorded trail API](storage-api.md#recorded-trail-api-for-np-21) |

Full repository navigation is in the [documentation index](index.md); the root
[README](../README.md) is the user-facing project entry point.

## Design decisions

- **One hardware owner.** Only the collector opens GPIO/I2C for station operation.
  A process-wide lock prevents the calibration tool or another collector from
  claiming the same device concurrently. HTTP workers read SQLite, not hardware.
- **Separate collection and serving processes.** This avoids hardware acquisition
  being tied to browser requests or Flask worker count. `start-dev.sh` and
  `start-demo.sh` supervise both processes for a demonstration. There is no
  committed `systemd` unit or automatic boot configuration.
- **Local, mode-bound persistence.** SQLite stores original sample and
  classification records. Hardware and simulation use separate databases and
  cannot silently be mixed. The API is read-only except the explicitly scoped
  recorded-point capture/reset routes.
- **Explicit simulation.** Simulation must be selected by configuration; a missing
  driver, network service or reading never changes hardware mode into synthetic data.
- **Evidence-bound experimental index.** LTCI uses a versioned profile, original
  timestamps and explicit quality/freshness checks. It is environmental guidance,
  not a safety or accessibility certification. See the [limits and evidence](trail-condition-index.md#data-quality-and-interpretation-limits).
- **Optional integrations stay optional.** MQTT does not block acquisition or
  visitor feedback. Weather supplements only unavailable local ambient fields and
  is not substituted into the stored sensor history or LTCI.
- **One physical station, sequential demonstration points.** The five trail points
  are illustrative logical locations, not five installed devices or continuous
  route coverage. Their coordinates and distances are demo configuration.

## Original proposal versus current API

The initial proposal's unversioned paths (`/api/moisture`, `/api/status`, etc.)
are historical requirements, not released endpoints. The implemented monitoring
routes live under `/api/v1`; the schemas, filters, errors and examples are in the
[station API reference](storage-api.md#json-contract) and [weather guide](weather.md).
There is no published OpenAPI specification yet; it is tracked by
[issue #15](https://github.com/KevinSaurel/NaturePath/issues/15). The map and
capture-control backoffice is tracked by [issue #21](https://github.com/KevinSaurel/NaturePath/issues/21).
