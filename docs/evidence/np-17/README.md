# NP-17 Raspberry Pi validation — 9 December 2026

The station operator confirmed that all 117 automated tests passed on the
Raspberry Pi and reported the following observations from the physical station.

| Condition | Operator observation |
| --- | --- |
| Real sensors, Flask stopped | The subscriber received MQTT telemetry every five seconds. The sample and classification identifiers were consistent. |
| Mosquitto unavailable | Physical visitor feedback remained operational during the broker failure. |
| Mosquitto restarted | MQTT publishing resumed automatically while the same collector continued running. |
| Controlled SQLite persistence failure | MQTT publishing and physical visitor feedback both continued. |

The [MQTT guide](../../guides/mqtt.md#reproduce-the-raspberry-pi-checks) describes how
to repeat the checks. The [subscriber JSON example](subscriber-cycle.json) comes
from the earlier development run with simulated sensors.
