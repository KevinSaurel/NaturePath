# NaturePath

NaturePath is an experimental Raspberry Pi 5 station that helps visitors check
environmental conditions at a trail entrance.

## Overview

Visitors can press a button to check conditions before starting a walk. The
station measures soil moisture, water contact, temperature, humidity and
inclination. It combines soil, water and inclination in an experimental Local
Trail Condition Index (LTCI) and presents the result through an LCD, LED bar and
buzzer. Operators can review readings, history and device health in a web
dashboard. A demonstration mode uses one station to record five illustrative
trail points in sequence.

On a prepared Raspberry Pi, run `bash start-demo.sh` to start the dashboard,
collector and local MQTT telemetry with persistent recorded points. See the
[setup and startup guide](docs/guides/development.md#run-on-a-raspberry-pi).

## Technologies

| Technology | Purpose |
| --- | --- |
| Raspberry Pi 5 and Grove | Analogue, digital GPIO and I²C sensing and visitor feedback |
| Python 3.11+ | Acquisition, classification, feedback and telemetry |
| SQLite | Local sample history and recorded trail points |
| Flask, HTML, CSS and JavaScript | Monitoring dashboard and JSON REST API |
| OpenAPI and Swagger UI | API specification and interactive reference |
| Open-Meteo and MQTT | Optional ambient estimates and station-cycle publishing |

## Repository Structure

```text
NaturePath/
├── src/naturepath/          # Python package
│   ├── collector.py         # Station acquisition and persistence entry point
│   ├── acquisition.py       # Sampling loop and diagnostic CLI
│   ├── hardware.py          # Grove sensors and actuators
│   ├── classification.py    # Local condition index
│   ├── feedback.py          # Button and visitor outputs
│   ├── storage.py           # SQLite persistence
│   ├── api.py               # Flask API and dashboard entry point
│   ├── calibration.py       # Calibration workbench
│   └── templates/, static/ # Web pages and assets
├── scripts/                 # Diagnostics, calibration and API contract checks
├── tests/                   # Automated verification
├── docs/                    # Guides, references and validation evidence
├── data/                    # Local runtime data directory
├── start-dev.sh             # Raspberry Pi launcher for live feedback
├── start-demo.sh            # Raspberry Pi launcher for recorded trail feedback
├── pyproject.toml           # Python package and dependencies
└── openapi.yaml             # Station REST API specification
```

## Documentation

- [Documentation Index][documentation] — Architecture, components, hardware and technical specifications.
- [Development Guide][development] — Environment setup, configuration and execution.

## Team

Hugo Arenaza, Kevin Saurel and Ruben Alonso. IoT Final Project 2026–27,
University of Deusto. [GitHub Project][project] · [GitHub Wiki][wiki]

[documentation]: docs/README.md
[development]: docs/guides/development.md
[project]: https://github.com/users/KevinSaurel/projects/2
[wiki]: https://github.com/KevinSaurel/NaturePath/wiki
