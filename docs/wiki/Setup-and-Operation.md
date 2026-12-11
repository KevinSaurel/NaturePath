# Setup and operation

Run these commands from the repository root. The [Development Guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/guides/development.md)
covers installation, Pi prerequisites and configuration.

## Simulation

Use Python 3.11 or later on Linux. Simulation uses synthetic readings and a
separate SQLite database, with no Grove hardware required.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Start the collector and API in separate terminals.

```bash
NATUREPATH_MODE=simulation .venv/bin/python -m naturepath.collector
NATUREPATH_MODE=simulation .venv/bin/python -m naturepath.api
```

## Raspberry Pi

Prepare the Grove environment and check the [wiring](Hardware-and-Calibration)
before running one launcher at a time. Both launchers start acquisition and
Flask together.

| Command | Mode and visitor feedback |
| --- | --- |
| `bash start-dev.sh` | Development with physical sensors. The button reports the current local condition. |
| `bash start-demo.sh` | Demonstration with physical sensors and a separate database. The button reports the recorded five-point trail condition. |

Open the dashboard and check for the expected mode and a recent sample. Use
Ctrl-C to stop the launchers or each simulation process.

## Services

| Service | Default port | Access |
| --- | --- | --- |
| Flask dashboard, REST and Swagger UI | TCP 5000 | Dashboard at `/`, REST under `/api/v1`, Swagger UI at `/docs` |
| Calibration workbench | TCP 5050 | Separate launcher, `bash scripts/run_calibration.sh`. Stop the hardware collector first. |
| MQTT broker | TCP 1883 | Optional, when a broker is configured |
| SQLite | None | Local file shared by the collector and API |

Direct API runs listen on `127.0.0.1` by default. The Pi launchers listen on all
interfaces by default, so a browser on the same trusted LAN can use the Pi's IP
address. The development server has no authentication or TLS.
