# NaturePath

NaturePath is an experimental Raspberry Pi 5 station for monitoring trail
conditions. It combines Grove sensor readings, an explainable local condition
index, SQLite history, a Flask dashboard/API and button-activated visitor
feedback. Optional MQTT publishes station cycles to a local broker.

The software and Raspberry Pi checks are implemented for the current release.
Calibration remains experimental; the prototype does not certify trail safety,
accessibility or sensor accuracy. Read the [known limitations](docs/index.md#evidence-and-limitations)
before interpreting results.

**Team:** Hugo Arenaza, Kevin Saurel and Ruben Alonso · University of Deusto,
2026–2027.

## Run

On the prepared Raspberry Pi, `bash start-dev.sh` starts the local station and
`bash start-demo.sh` starts the recorded five-point demonstration. Both launchers
use the configured hardware profile and start the collector and API together.
Review [hardware setup](docs/hardware.md) and the [station operation guide](docs/storage-api.md)
before connecting or running hardware.

For software-only setup, simulation, configuration, REST examples, service
ownership, restart checks and troubleshooting, follow the [documentation index](docs/index.md).
The separate [calibration workbench](docs/calibration.md) is an operator tool,
not the monitoring service.

## Implementation

- `src/naturepath/`: hardware and acquisition, classification, feedback,
  persistence, API, weather and MQTT modules.
- `src/naturepath/templates/` and `static/`: monitoring and calibration interfaces.
- `scripts/`: calibration launcher and environment diagnostic.
- `tests/`: hardware-independent unit and process integration tests.
- `docs/evidence/`: preserved calibration, test and Raspberry Pi evidence.

The [OpenAPI 3.1.2 specification](openapi.yaml) documents the station REST API.
Swagger UI is available at `/docs` on the running Flask server
(`http://localhost:5000/docs` when accessed locally).
It supports interactive GET requests and requires browser Internet
access to load the Swagger UI assets.
The recorded-trail operator backoffice is tracked separately. There is no committed
`systemd` unit; the shell launchers manage the collector/API pair for development and demonstrations.

## Project links

- [Documentation index](docs/index.md)
- [GitHub Wiki (publication pending)](https://github.com/KevinSaurel/NaturePath/wiki)
- [Wiki source pages](docs/wiki/Home.md)
- [GitHub Project](https://github.com/users/KevinSaurel/projects/2)
- [Issues and release planning](https://github.com/KevinSaurel/NaturePath/issues)

The Wiki sources are versioned in `docs/wiki/`; the Wiki itself still needs its
first published page. Once published, it will be a concise release guide, while
the linked repository documents remain the canonical technical references and
evidence. The Project board is the planning source of truth.
