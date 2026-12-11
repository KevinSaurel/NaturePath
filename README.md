# NaturePath

NaturePath is an experimental Raspberry Pi 5 IoT station for inclusive access to nature. Wet ground, surface water and steep sections can make a walk more difficult, particularly for older visitors, people with reduced mobility and families with strollers. A visitor can request environmental guidance using a physical button, without a phone.

## What the station does

- Acquires soil moisture, surface water, ambient temperature and humidity, and inclination.
- Classifies local conditions with the experimental Local Trail Condition Index (LTCI). The LCD, LED bar and buzzer communicate the result on demand.
- Records five illustrative trail points sequentially with one station. The Global Trail Condition Index (GTCI) summarises the saved conditions.
- Stores measurements and classifications in SQLite; exposes a JSON REST API and a browser backoffice with Trail overview, Station monitoring and System health views.
- Publishes station cycles through MQTT and uses Open-Meteo as a fallback for unavailable ambient measurements when configured.
- Supports manual and autonomous systemd operation, and software simulation without hardware.

The prototype provides environmental guidance, not a guarantee of trail safety or accessibility. The five-point map is illustrative, not a network of deployed stations.

![NaturePath trail overview (simulation evidence)](docs/evidence/np-21/trail-overview.png)

## Hardware

| Grove module | Connection | Role |
| --- | --- | --- |
| Soil moisture | A0 (ADC 0) | Soil condition |
| Water sensor | A2 (ADC 2) | Surface water detection |
| Temperature/humidity (reported DHT11) | D5 (BCM 5) | Ambient context |
| 3-axis accelerometer | I²C (expected 0x4C) | Calibrated inclination |
| Red LED button | D24 (BCM 24/25) | Request and acknowledge feedback |
| Buzzer | D16 (BCM 16) | Audible feedback |
| LED bar | D22 (BCM 22/23) | Visual feedback |
| LCD 16×2 | I²C (expected 0x3E) | Text feedback |

See the [hardware reference](docs/architecture/hardware.md) for the wiring, driver compatibility and evidence. Switch off the Pi before changing connections.

## Architecture and technologies

```mermaid
flowchart LR
    S["Grove sensors"] --> C["Python collector · LTCI"]
    C --> F["Visitor feedback"]
    C --> DB[(SQLite)]
    DB -->|"Recorded GTCI"| F
    C -. MQTT .-> M["Mosquitto"]
    M --> SUB["Subscribers"]
    DB <-->|"Read and capture"| A["Flask API"]
    W["Open-Meteo"] -. ambient fallback .-> A
    A <--> UI["Web backoffice"]
    SYS["systemd · autonomous mode"] -. supervises .-> C
    SYS -. supervises .-> A
    SYS -. supervises .-> M
```

Python 3.11+, Grove-compatible Pi 5 drivers, Flask, HTML/CSS/JavaScript, SQLite, Paho MQTT, Mosquitto, Open-Meteo, OpenAPI/Swagger UI, optional Leaflet/OpenStreetMap and systemd. The broker is an operating-system service, not a Python module. See the [architecture and module guide](docs/architecture/architecture.md).

## Quickstart

On a prepared Raspberry Pi, from the repository root:

```bash
sudo apt install mosquitto mosquitto-clients
~/grove_env/bin/python -m pip install -e '.[dht,mqtt]'
bash start-demo.sh
```

Open `http://<pi-ip>:5000/` for the dashboard and `http://<pi-ip>:5000/docs` for Swagger UI. Stop with Ctrl-C. The alternative `bash start-dev.sh` uses live local feedback instead of the recorded trail.

For automatic startup after boot, stop manual launchers first and run:

```bash
bash scripts/install-services.sh
```

This installs and enables the collector and API services. To return to manual operation, stop both with `sudo systemctl disable --now naturepath-collector naturepath-api`.

For a hardware-free demonstration on Linux with Mosquitto and its clients installed:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -e '.[mqtt]'
bash start-demo.sh --simulate
```

The demo requires a local Mosquitto installation. See the [development guide](docs/guides/development.md) for prerequisites, weather coordinates, database paths, logs and troubleshooting. Never run two hardware collectors at the same time.

## Repository structure

```text
NaturePath/
├── src/naturepath/
│   ├── __init__.py          # Package marker
│   ├── collector.py         # Station entry point and cycle persistence
│   ├── acquisition.py       # Sampling loop and lifecycle
│   ├── hardware.py          # Real and simulated device adapters
│   ├── ownership.py         # Exclusive hardware lease
│   ├── sample.py            # Measurement format and quality
│   ├── classification.py    # Local index (LTCI)
│   ├── trail.py             # Point captures and global index (GTCI)
│   ├── feedback.py          # Button, LCD, LED and buzzer controller
│   ├── storage.py           # SQLite schema, queries and retention
│   ├── api.py               # Flask REST API and web pages
│   ├── analytics.py         # Recent sample statistics
│   ├── health.py            # Resource and component monitoring
│   ├── mqtt.py              # MQTT publisher and broker probe
│   ├── weather.py           # Open-Meteo fallback
│   ├── calibration.py       # Calibration workbench
│   ├── calibration_evidence.py # Calibration analysis and export
│   ├── templates/           # HTML pages
│   └── static/              # JavaScript, CSS and assets
├── deploy/                  # systemd unit templates and environment
├── scripts/                 # Install, launch, diagnose and validate
├── tests/                   # Automated tests
├── docs/                    # Guides, references, Wiki sources and evidence
├── data/                    # Local runtime data (ignored by Git)
├── start-dev.sh
├── start-demo.sh
├── requirements.txt
├── requirements-contract.txt # API validation dependencies
├── pyproject.toml
└── openapi.yaml             # REST API contract
```

## Documentation and verification

- [Documentation index](docs/README.md) · [Architecture and Python modules](docs/architecture/architecture.md)
- [Installation and operation](docs/guides/development.md) · [Hardware and wiring](docs/architecture/hardware.md)
- [LTCI and GTCI](docs/reference/trail-condition-index.md) · [REST API and SQLite](docs/reference/storage-api.md) · [OpenAPI](openapi.yaml)
- [Calibration](docs/guides/calibration.md) · [MQTT](docs/guides/mqtt.md) · [Weather fallback](docs/reference/weather.md)
- [Testing](tests/README.md) · [Final integration evidence](docs/evidence/np-14/README.md) · [Academic scope](docs/project/requirements.md)

## Team

Hugo Arenaza, Kevin Saurel and Ruben Alonso — University of Deusto, IoT Final Project 2026–27.
[GitHub Project](https://github.com/users/KevinSaurel/projects/2) · [GitHub Wiki](https://github.com/KevinSaurel/NaturePath/wiki)
