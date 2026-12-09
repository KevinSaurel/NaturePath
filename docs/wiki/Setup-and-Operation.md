# Setup and operation

## Raspberry Pi demonstration

Use the prepared Raspberry Pi environment and the configured hardware profile.
From the repository root, run one launcher:

```bash
~/grove_env/bin/python scripts/check_environment.py
bash start-dev.sh
# Or, for the recorded five-point demonstration:
bash start-demo.sh
```

The launchers start the collector and API together and stop the other process if
one exits. The API/dashboard listens on port 5000; the launchers default to
`0.0.0.0` for a trusted local network. The development server has no TLS or
authentication; do not expose it to the public Internet.

The environment diagnostic does not read sensors or activate outputs. Follow
the [installation and station guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/storage-api.md)
and [hardware preflight](https://github.com/KevinSaurel/NaturePath/blob/main/docs/acquisition.md#real-pi-check-and-three-minute-run)
before connecting or operating the Pi. The `start-dev.sh` and `start-demo.sh`
launchers use `~/grove_env/bin/python` by default; `PYTHON_BIN` can select another
interpreter. The package requires Python 3.11 or newer.

## Software-only simulation

Simulation is an explicit mode and uses a separate database/profile. It never
silently replaces a failed hardware reading. See the [station guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/storage-api.md)
for the two-process simulation commands, database settings, HTTP examples and
restart procedure.

## Calibration workbench

The visual calibration tool is separate from the monitoring service. It starts
disarmed; sensor acquisition and output checks require explicit operator actions.
See the [calibration procedure](https://github.com/KevinSaurel/NaturePath/blob/main/docs/calibration.md)
before using it. Preserve raw captures and do not present simulation exports as
physical measurements.