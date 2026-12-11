# System architecture

NaturePath is a single Raspberry Pi station with two independent application processes: the collector owns the hardware, while Flask provides the operator interface and REST API. SQLite is the shared persistence layer. Mosquitto is an independent MQTT broker. A failure in a remote integration does not make it a dependency of local classification or visitor feedback.

```mermaid
flowchart LR
    subgraph Pi["Raspberry Pi 5"]
        S["Grove sensors"] --> C["Collector: sample + LTCI"]
        B["Visitor button"] --> F["Feedback controller"]
        C -->|"Live LTCI"| F
        F --> O["LCD · LED bar · buzzer"]
        C --> DB[("SQLite: samples, classifications, captures")]
        DB -->|"Recorded GTCI"| F
        C -. "Paho MQTT" .-> M["Mosquitto broker"]
        DB <-->|"Read / capture / reset"| A["Flask REST API"]
        SYS["systemd (automatic mode)"] -. supervises .-> C
        SYS -. supervises .-> A
        SYS -. supervises .-> M
    end
    A <-->|"HTTP / JSON"| UI["Operator browser"]
    W["Open-Meteo"] -. ambient fallback .-> A
    M --> SUB["MQTT subscribers"]
```

## From a measurement to feedback

1. `collector.main()` loads the runtime mode, calibration, retention and MQTT settings, then calls the acquisition runner. Only the hardware collector holds the Grove lease.
2. `acquisition.collect()` periodically reads the device under a shared I/O lock. `sample.make_sample()` creates a timestamped record with units, quality, validity and original observation times.
3. `classification.classify()` checks the calibration and mandatory readings (soil, water, inclination), then evaluates LTCI. Temperature/humidity are context only. Invalid or expired required data produce `unavailable`, not a fabricated zero score.
4. `collector.cycle_writer()` assigns a common cycle ID, hands telemetry to the MQTT worker when enabled, and persists the sample and classification together in SQLite. A failed write is reported by the health monitor; the feedback path is not a network request.
5. The visitor feedback controller independently polls the button. In live mode it displays the current valid LTCI. In demo mode it reads the saved trail summary (GTCI) and relevant distance. Outputs return to idle after the consultation.
6. Flask reads SQLite and exposes current and historical data. Operators can save or replace the latest valid sample for an illustrative point or reset all point associations. The browser does not directly access GPIO.

## Python modules

The package is in [`src/naturepath/`](../../src/naturepath/). The following map explains responsibilities and the key interfaces; it is not an exhaustive function reference.

### Acquisition and hardware

- **`collector.py`** — Application entry point. `main()` configures the station and invokes `acquisition.run()`. `cycle_writer()` connects sampling to `storage.persist()`, MQTT and collector heartbeat reporting. It uses the same ID for the sample and its classification.
- **`acquisition.py`** — Controls periodic acquisition and shutdown. `open_device()` opens a hardware or simulated adapter with an I/O lock; `collect()` schedules cycles; `visitor_emit()` connects classification, feedback and persistence. `run()` handles SIGINT/SIGTERM and resource cleanup. The nominal interval is five seconds.
- **`hardware.py`** — Device adapter. `Hardware.read()` combines ADC, accelerometer, DHT11 and button observations; individual failures are isolated. `tilt_degrees()` calculates the angle between acceleration vectors. Output methods drive the LCD, LED bar and buzzer. `SimulatedHardware` exposes the same interface without GPIO. See [wiring](hardware.md).
- **`ownership.py`** — `hardware_lease()` uses a process-level file lock to prevent the collector and calibration workbench from controlling the same hardware concurrently. This is separate from the in-process I/O lock that serialises access between acquisition and feedback workers.
- **`sample.py`** — Normalises device readings. `sensor_sample()` represents units, values, quality and timestamps; `make_sample()` builds the complete record. `sensor_max_age()` defines freshness from the acquisition interval. Cached DHT values retain their observation time.

### Classification and physical feedback

- **`classification.py`** — Implements LTCI v1.2. `load_calibration_profile()` validates the calibration; `IndexConfig` and `AdcDomains` describe scoring settings and supported ranges; `classify()` checks freshness, quality and calibration and evaluates the severity rules through `_score()`. See [indices](../reference/trail-condition-index.md).
- **`trail.py`** — Manages five fixed illustrative points. `capture_point()` validates a sample and replaces the association for a point; `trail_snapshot()`/`trail_summary()` calculate coverage, worst known score and GTCI; `reset_trail()` clears associations rather than directly deleting acquisition history. Saved captures remain fixed until replaced or reset.
- **`feedback.py`** — `VisitorFeedbackController` debounces the physical button, chooses live or recorded condition, and renders timed output patterns. `update_condition()`, `tick()`, `start()` and `stop()` manage the feedback lifecycle. The controller refreshes recorded results separately from slow acquisition. See [physical procedure](../reference/storage-api.md#five-point-raspberry-pi-reproduction-procedure).

### Data and operator API

- **`storage.py`** — `Database` binds a database to its acquisition mode; `Retention` configures age and count limits. `connection()` manages SQLite connections, schema migration and foreign keys; writes use WAL. `persist()` atomically stores sample/readings/classification and prunes ordinary history. `cycles()` retrieves filtered history. Captured samples are protected from ordinary retention while referenced.
- **`api.py`** — `create_app()` constructs Flask routes, input validation and JSON error handling. It serves the dashboard, Swagger and 11 REST operations including current data, historical data, health and trail capture/reset. The API reads/writes SQLite but does not own sensors. See [REST and SQLite](../reference/storage-api.md) and [OpenAPI](../../openapi.yaml).
- **`analytics.py`** — `recent_analytics()` fetches recent cycles; `compute_window_analytics()` summarises up to 100 cycles, including mean/median, valid and excluded counts and chart series. It filters incompatible units and unusable observations and does not substitute Open-Meteo values into measured history.
- **`health.py`** — `HealthMonitor.snapshot()` reports CPU temperature/load, memory, disk, uptime, collector activity, SQLite and MQTT status. It reads OS interfaces, uses persisted activity/heartbeat data, and optionally checks the configured systemd unit and publisher status file. `record_collector_heartbeat()` records persistence failures and recovery. Component status and fresh acquisition are distinct.

### External integrations

- **`mqtt.py`** — `broker_from_env()` and `publication_settings()` configure the broker, topic and QoS. `mqtt_output()` provides an asynchronous Paho publisher, with a bounded latest-cycle handoff and reconnect backoff. `probe_broker()` performs an MQTT handshake. The worker is not the broker: Mosquitto runs independently. See [MQTT](../guides/mqtt.md).
- **`weather.py`** — `fetch_current()` requests outdoor estimates; `WeatherCache` refreshes them on demand in a background thread, with expiry and retry backoff. `effective_environment()` selects a fresh local value first and only fills an unavailable field from a valid estimate. The source and timestamp remain explicit. See [weather](../reference/weather.md).

### Calibration tools

- **`calibration.py`** — Separate Flask workbench. `Workbench` runs acquisition, labelled captures and output checks; `summarise()` and `build_profile()` derive a calibration profile; `create_app()` exposes the workbench UI and endpoints. Stop the hardware collector before opening it.
- **`calibration_evidence.py`** — `analyse()` derives calibration evidence from saved captures and operator context; `export()` writes the analysis and supporting files; `digest()` tracks file provenance. See the [calibration guide](../guides/calibration.md) and [NP-07 evidence](../evidence/np-07/calibration-results-2026-11-29.md).
- **`__init__.py`** — Package marker; it is not a service or execution entry point.

## Frontend

`templates/monitoring.html` defines the three operator views. `static/monitoring.js` fetches JSON from `/api/v1`, maintains the live snapshot and renders the selected view. `monitoring.css` provides layout and status styling. The browser periodically refreshes the snapshot, point list, analytics and health; chart gaps and unavailable states are not converted to fabricated values.

| View | Purpose |
| --- | --- |
| Trail overview | Select a point, inspect live conditions, save/replace a capture, reset the trail and read GTCI. The illustrated map works offline; optional Leaflet/OpenStreetMap uses network resources and illustrative coordinates. |
| Station monitoring | Inspect current sensor values, LTCI, ambient source and recent charts/statistics. |
| System health | Inspect host resources, collector acquisition, SQLite and MQTT status. |

The JavaScript `runTrailAction()` issues capture/reset requests and refreshes the UI. The API remains responsible for validating writes. `templates/calibration.html` and `static/calibration.*` belong to the separate workbench; `templates/swagger.html` loads the station OpenAPI specification.

## Runtime and failure boundaries

| Component | If unavailable |
| --- | --- |
| Collector | No new samples or telemetry; the API can still expose recorded data. Current LTCI expires. Under systemd an unexpected failure triggers a restart. |
| API | Web/REST unavailable; the collector continues acquisition, persistence, physical feedback and MQTT. |
| Mosquitto | No broker delivery; local sampling and persistence continue. Paho retries and delivery resumes when available. Messages may be missed during the outage. |
| SQLite | Persistence and DB-dependent API operations may fail; MQTT and live acquisition are separate. Recorded feedback cannot rely on inaccessible storage. |
| DHT11 / Open-Meteo | Local ambient data take priority; fallback requires valid coordinates and provider availability. Neither is a mandatory LTCI input. |
| Mandatory LTCI input | The local index becomes unavailable until usable input is restored. |

The collector uses threads/events for acquisition lifecycle, button polling and MQTT I/O; the API can fetch weather asynchronously. SQLite is shared across processes, not through shared Python memory. systemd supervises the processes in autonomous mode; the shell launcher supervises them in manual mode. Never run both modes simultaneously.

## Entry points

| Entry point | Use |
| --- | --- |
| `python -m naturepath.collector` | Periodic acquisition, classification, feedback and persistence |
| `python -m naturepath.api` | Flask dashboard, REST and Swagger |
| `bash start-dev.sh` / `bash start-demo.sh` | Foreground station with live / recorded feedback; `--simulate` is supported |
| `bash scripts/install-services.sh` | Install systemd unit templates and enable independent application services |
| `python -m naturepath.acquisition` | Diagnostic JSON Lines stream |
| `bash scripts/run_calibration.sh` | Separate calibration workbench |
| `python -m naturepath.calibration_evidence` | Offline calibration export |

See the [development guide](../guides/development.md) for installation, configuration and logs, and [requirements](../project/requirements.md) for academic scope.
