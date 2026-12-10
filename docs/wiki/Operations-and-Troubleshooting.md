# Operations and troubleshooting

## Process and hardware ownership

The collector owns GPIO/I2C and the API reads SQLite. Run one collector only.
The development and demo shell launchers coordinate shutdown, but there is no
committed `systemd` unit or automatic boot service. Do not delete the hardware
lock file to resolve a busy-device error; identify and stop the owning process.
See the [acquisition ownership and preflight guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/acquisition.md).

## Common checks

- **No current sample or HTTP 503:** confirm the collector is running, both
  processes use the same `NATUREPATH_MODE` and `NATUREPATH_DB_PATH`, and the API
  can read the initialized SQLite database.
- **`unavailable` condition:** inspect per-sensor quality, original observation
  times, profile mode/wiring and reason codes. Do not replace missing readings
  with zero or assume weather data is a physical sensor observation.
- **Hardware busy:** stop the other collector or calibration process only after
  identifying its owner. Follow the [device preflight](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/acquisition.md#real-pi-check-and-three-minute-run).
- **Weather unavailable:** check the API process coordinates and network access.
  Local acquisition and visitor feedback continue; estimates are clearly
  identified in `/api/v1/environment`.
- **MQTT disconnected:** verify broker address, port and topic. MQTT is optional;
  the collector continues local acquisition and feedback and reconnects with
  backoff. See [MQTT operations](https://github.com/KevinSaurel/NaturePath/blob/main/docs/guides/mqtt.md).

## Verification

Run the [automated suite](https://github.com/KevinSaurel/NaturePath/blob/main/tests/README.md)
from Python 3.11 or newer. Tests and simulation do not verify physical wiring,
calibration accuracy, boot-time service behavior or independent reproducibility.
The Raspberry Pi validation reports identify which hardware scenarios an
operator actually exercised.