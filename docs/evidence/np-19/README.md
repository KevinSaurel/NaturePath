# NP-19 — Systemd validation

Date: 2026-12-11
Environment: Raspberry Pi 5, hardware mode.

## Results

- Collector, REST API and Mosquitto enabled and active.
- Dashboard and physical station operation verified.
- API requests returned HTTP 200.
- Service logs available through journalctl.

## Failure recovery

The collector was terminated using SIGKILL.

| Property | Before failure | After recovery |
| --- | --- | --- |
| MainPID | 9253 | 9434 |
| NRestarts | 0 | 1 |

Systemd restarted the collector automatically.
Normal station operation resumed without manual intervention.

## Boot validation

All three services started automatically after reboot. Station operation verified without manual intervention.
