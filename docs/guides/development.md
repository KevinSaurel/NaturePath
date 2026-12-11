# Development Guide

Run commands from the repository root on Linux with Python 3.11 or newer. Use
simulation for software development and a prepared Raspberry Pi 5 for physical
sensing and visitor feedback.

## Set up the environment

For simulation, install the package in a virtual environment. Simulation uses
synthetic readings and needs no GPIO or I²C devices.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

On the Pi, use the lab's Grove environment with a Pi 5-compatible GPIO backend
and I²C access. Check the [wiring](../architecture/hardware.md#configured-connection-plan-19-november-2026)
and [hardware ownership preflight](../reference/acquisition.md#real-pi-check-and-three-minute-run).
Install the package and DHT driver in that environment if needed.

```bash
~/grove_env/bin/python -m pip install -e '.[dht,mqtt]'
~/grove_env/bin/python scripts/check_environment.py
```

The diagnostic checks Python, discoverable modules and visible devices. Sensor
readings and feedback require a physical run.

## Run in simulation

Start the collector in one terminal and the API in a second terminal.

```bash
NATUREPATH_MODE=simulation .venv/bin/python -m naturepath.collector
```

```bash
NATUREPATH_MODE=simulation .venv/bin/python -m naturepath.api
```

Open the dashboard at <http://127.0.0.1:5000/> and Swagger UI at
<http://127.0.0.1:5000/docs>. After the collector writes a cycle, check the
station response and verify it reports `"mode": "simulation"`.

```bash
curl -fsS http://127.0.0.1:5000/api/v1/status
```

Use Ctrl-C in each terminal to stop that process. For a software rehearsal of
recorded trail mode, add `--feedback demo` to the collector command and follow the
[five-point procedure](../reference/storage-api.md#five-point-raspberry-pi-reproduction-procedure).

## Run on a Raspberry Pi

Run one launcher at a time after the hardware preflight.

| Command | Visitor feedback | SQLite file |
| --- | --- | --- |
| `bash start-dev.sh` | Latest local condition | `data/np10-pi-validation.db` |
| `bash start-demo.sh` | Recorded five-point trail condition | `data/demo.db` |

Install Mosquitto 2.x and its clients once with `sudo apt install mosquitto mosquitto-clients`.
Then run `bash start-demo.sh` for the whole demonstration. The launcher checks
Python dependencies and the profile, enables MQTT and probes the configured
endpoint with an MQTT connection handshake. It reuses an operational broker or starts
Mosquitto on loopback. A remote endpoint must already be running. The API and
collector inherit the same MQTT settings. To watch a real cycle in another terminal, run
`mosquitto_sub -h 127.0.0.1 -t naturepath/v1/cycles -C 1 -W 20`.
See the [MQTT guide](mqtt.md) for alternate ports, topics and QoS.

Development keeps MQTT disabled by default. Setting `NATUREPATH_MQTT_ENABLED=1`
in development connects to an operator-managed broker. For a software rehearsal,
`bash start-demo.sh --simulate` selects `.venv/bin/python`, the simulation
profile and `data/demo-simulation.db`. Install the MQTT extra in that environment with
`.venv/bin/python -m pip install -e ".[mqtt]"`. The development equivalent uses
`data/dev-simulation.db`. Set `NATUREPATH_DB_PATH` to override simulation storage.

Both scripts default to hardware mode and to `~/grove_env/bin/python`.
Use `PYTHON_BIN` to select another prepared interpreter. The scripts bind the
API to `0.0.0.0:5000` by default. From a trusted LAN, open the Pi's address on
port 5000. For Pi-only access, set `API_HOST=127.0.0.1` when starting the launcher.
The development server has no authentication or TLS.

Press Ctrl-C to stop the collector, API and any broker started by the launcher.
A pre-existing broker continues running. A collector or API exit ends the launcher.
After a broker outage the station continues collecting and the publisher retries
when the broker returns. 

## Run with systemd

NaturePath supports two execution modes:

- **Automatic:** systemd starts the collector and REST API on boot and restarts them on failure.
- **Manual:** `bash start-demo.sh` or `bash start-dev.sh` runs the application in the foreground.

Both modes reuse the existing application. Do not run them simultaneously.

### Installation

Stop the manual launcher and prepare the Python environment and Mosquitto first (see above). Ensure the broker is enabled, then run the installer as the normal Pi user, not with `sudo`:

```bash
sudo systemctl enable --now mosquitto
bash scripts/install-services.sh
```

The installer resolves the repository path, user and `grove_env` interpreter, verifies the unit templates, installs them into `/etc/systemd/system/`, reloads systemd and enables/starts both services. `deploy/naturepath.env` is shared by the services; it defaults to hardware, demo feedback, `data/demo.db`, MQTT on loopback and five-second acquisition. The feedback mode is set in the collector unit. Mosquitto is managed independently.

For Open-Meteo under systemd, supply actual station coordinates in the deployment environment file and restart the API. For manual launchers export `NATUREPATH_LATITUDE` and `NATUREPATH_LONGITUDE` before starting. Do not commit deployment-specific secrets or private location data; coordinate settings are optional. See the [weather reference](../reference/weather.md).

After pulling changes to unit templates, rerun the installer if needed; restart the services to load changed application code/configuration. Stop the station before any calibration workbench run.

### Service management

```bash
sudo systemctl start naturepath-collector naturepath-api
sudo systemctl stop naturepath-collector naturepath-api
sudo systemctl restart naturepath-collector naturepath-api
systemctl status naturepath-collector naturepath-api
```

Enable or disable automatic startup:

```bash
sudo systemctl enable --now naturepath-collector naturepath-api
sudo systemctl disable --now naturepath-collector naturepath-api
```

### Logs

```bash
journalctl -u naturepath-collector -f
journalctl -u naturepath-api -f
journalctl -u mosquitto -f
```

Use `-n 50` to display the latest 50 entries or `-b` to filter logs from the current boot.

### Switch to manual mode

```bash
sudo systemctl stop naturepath-collector naturepath-api
bash start-demo.sh
```

Stop the manual launcher with Ctrl-C before restarting the systemd services.

Both systemd and the demo launcher use `data/demo.db`.

## Services

| Service | Default address | Availability |
| --- | --- | --- |
| Backoffice | `http://localhost:5000/` | API running |
| REST API | `http://localhost:5000/api/v1/status` | API running |
| Swagger UI | `http://localhost:5000/docs` | API running |
| OpenAPI | `http://localhost:5000/openapi.yaml` | API running |
| Calibration workbench | `http://localhost:5050/` | Separate launcher |
| MQTT broker | `localhost:1883` | Enabled by default for the demo, optional in development |
| SQLite | Local database file | No network port |

For remote access, replace `localhost` with the Raspberry Pi IP address and ensure the service listens on the appropriate network interface.

Swagger UI requires Internet access. The calibration workbench requires exclusive hardware access.
## Configuration

| Setting | Default and use |
| --- | --- |
| `NATUREPATH_MODE` | `hardware` for direct runs. Set to `simulation` in both terminals for a software-only run. |
| `NATUREPATH_DB_PATH` | Direct runs use `data/naturepath.db` or `data/simulation.db`. Set the same path in both processes when overriding. The Pi launchers select the files listed above. |
| Collector `--interval`, `--node-id` | Five seconds and `naturepath-01` for direct runs. Use `NATUREPATH_INTERVAL` and `NATUREPATH_NODE_ID` with the launchers, which default to `naturepath-pi5` for the node ID. |
| Collector `--profile` | [Hardware profile](../evidence/np-07/profile.json) or [simulation profile](../examples/simulation-profile.json), selected by mode. Use `NATUREPATH_PROFILE` with the Pi launchers. |
| API `--host`, `--port` | `127.0.0.1:5000` for direct runs. Use `API_HOST` and `API_PORT` with the launchers. |
| `NATUREPATH_MAX_AGE_SECONDS`, `NATUREPATH_MAX_SAMPLES` | Keep up to 86,400 seconds and 10,000 ordinary samples, subject to [retention rules](../reference/storage-api.md#ownership-and-persistence). |

To enable optional integrations, follow the [Open-Meteo configuration](../reference/weather.md)
and [MQTT broker setup](mqtt.md). The [calibration workbench](calibration.md)
runs separately and requires exclusive hardware access.

## Verify the run

- Check `/api/v1/status` and the dashboard for the expected mode and a recent sample.
- If the API reports no samples or an inaccessible database, check the collector
  logs, matching mode and database path, and access to the SQLite directory.
- On the Pi, use the [physical acceptance procedure](../reference/storage-api.md#raspberry-pi-acceptance-procedure)
  to compare the current result with the LCD, LED bar and buzzer and check persistence across a restart.
- For software changes, run the [automated tests](../../tests/README.md).
