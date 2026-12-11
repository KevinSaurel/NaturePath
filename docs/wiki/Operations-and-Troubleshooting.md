# Operations and troubleshooting

## Running the station

The Pi launchers run in the foreground and stop both processes when either
exits. Health monitoring can report the state of a configured, loaded systemd
unit. This checkout has no systemd service units or automatic startup setup.

The read-only operator dashboard at `/` shows current conditions, history,
recent analytics, device health and environmental data sources. Use the REST
API to save, review or reset five-point captures. The interactive trail map
and capture backoffice are pending. See the [five-point procedure](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/storage-api.md#five-point-raspberry-pi-reproduction-procedure)
and [backoffice scope](https://github.com/KevinSaurel/NaturePath/issues/21).

## Common problems

| Symptom | What to check |
| --- | --- |
| No samples (HTTP 404) or database unavailable (HTTP 503) | Confirm the collector is running and both processes use the same mode and SQLite path. Check database initialization, directory access and collector logs. |
| Local condition shows `unavailable` | Check the reason codes, sensor quality, observation times and calibration profile. |
| Recorded trail condition shows `unavailable` | Check how many of the five points have been captured. |
| Hardware busy | Identify and stop the process holding the hardware lease, such as another collector or the calibration workbench. Leave the lock file in place. |
| Weather unavailable | Check that the Flask process has valid station coordinates and Internet access. Local acquisition and visitor feedback continue. |
| MQTT disconnected | Check the broker host, port and topic. The publisher retries with backoff while the collector continues local acquisition. |

See the [hardware preflight](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/acquisition.md#real-pi-check-and-three-minute-run)
and [MQTT operations guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/guides/mqtt.md) for detailed checks.
