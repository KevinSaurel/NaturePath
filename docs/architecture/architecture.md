# System architecture

NaturePath runs a collector and a Flask server on a single Raspberry Pi. The
collector owns GPIO and I²C. It acquires each sample, evaluates the Local Trail
Condition Index (LTCI) and persists the sample and result together. The button
displays the latest valid local result or the recorded trail summary, depending
on the selected feedback mode. The server uses SQLite for monitoring, history
and trail captures.

```mermaid
flowchart LR
    Sensors["Grove sensors or simulator"] --> Collector["Collector: acquisition and LTCI"]
    Collector --> Feedback["Button, LCD, LED bar and buzzer"]
    Collector --> SQLite[("SQLite")]
    Collector -. optional .-> MQTT["MQTT broker"]
    SQLite --> Flask["Flask REST API"]
    Flask --> Dashboard["Monitoring dashboard"]
    Flask -->|"capture and reset"| SQLite
    SQLite -->|"recorded trail summary"| Feedback
    OpenMeteo["Open-Meteo"] -. ambient fallback .-> Flask
```

## Python modules

All modules live in [`src/naturepath/`](../../src/naturepath/).

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Package marker. |
| `hardware.py` | Accesses Grove devices and supplies the simulation adapter. |
| `ownership.py` | Acquires process-level hardware locks shared by station and calibration tools. |
| `sample.py` | Represents timestamped readings, quality and sample metadata. |
| `acquisition.py` | Schedules sampling, applies the level reference and passes cycles to classification and output callbacks. |
| `classification.py` | Evaluates the experimental LTCI using calibration, input quality and freshness. |
| `feedback.py` | Debounces the visitor button and drives time-limited LCD, LED and buzzer output. |
| `collector.py` | Configures acquisition and feedback, assigns cycle IDs, writes SQLite and dispatches optional telemetry. |
| `storage.py` | Manages mode-bound SQLite storage, schema migration, queries and retention. |
| `trail.py` | Manages logical point captures and computes the recorded Global Trail Condition Index (GTCI). |
| `api.py` | Serves the dashboard, station REST routes and Swagger UI. |
| `analytics.py` | Summarizes recent persisted cycles and their data quality. |
| `health.py` | Reports host resources, collector activity, storage status and optional broker reachability. |
| `weather.py` | Fetches and caches Open-Meteo estimates for unavailable local ambient fields. |
| `mqtt.py` | Publishes station cycles asynchronously to an optional broker. |
| `calibration.py` | Serves the separate operator workbench for recording and labelling samples. |
| `calibration_evidence.py` | Exports derived calibration evidence from saved captures. |

## Entry points

| Entry point | Use |
| --- | --- |
| `python -m naturepath.collector` | Run periodic acquisition, classification, feedback and persistence. |
| `python -m naturepath.api` | Serve monitoring at `/`, Swagger UI at `/docs` and station operations under `/api/v1`. |
| `bash start-dev.sh` or `bash start-demo.sh` | Start both processes on the Pi with live or recorded trail feedback. |
| `python -m naturepath.acquisition` | Inspect the [acquisition stream](../reference/acquisition.md) as JSON Lines. |
| `bash scripts/run_calibration.sh` | Start the [calibration workbench](../guides/calibration.md). |
| `python -m naturepath.calibration_evidence` | [Export saved calibration evidence](../guides/calibration.md#records-profiles-and-exports) offline. |

## Runtime boundaries

- **Hardware ownership.** Run one acquisition process at a time. The hardware
  lease excludes the calibration workbench and other acquisition processes while
  the station is running. Flask accesses station data through SQLite.
- **Data provenance.** SQLite databases are bound to hardware or simulation mode.
  Open-Meteo estimates appear in the API's ambient view. The stored sensor
  readings and LTCI retain their original local provenance.
- **Optional telemetry.** MQTT publication runs independently of SQLite writes.
  Both paths use the same cycle ID for correlation.
- **Recorded trail.** One physical station captures five illustrative locations
  in sequence. API capture and reset requests update the recorded trail, while
  the monitoring routes read station state and history.

The [requirements](../project/requirements.md) trace the released implementation to the
proposal. See the [REST and SQLite reference](../reference/storage-api.md) for the versioned
API and storage contracts, and the [Development Guide](../guides/development.md)
for execution.
