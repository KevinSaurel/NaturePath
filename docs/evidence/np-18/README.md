# NP-18 Raspberry Pi hardware validation

The station operator reported these results for [PR #37](https://github.com/KevinSaurel/NaturePath/pull/37) on 10 December 2026.

| Check | Operator observation |
|---|---|
| Python suite | All 126 tests passed on the Raspberry Pi using `grove_env`. |
| Acquisition and classification | The station acquired physical sensor readings and produced a valid LTCI classification. |
| Device health | The reported health metrics were consistent with Raspberry Pi OS readings. This was a qualitative comparison. |
| SQLite write failure | Monitoring detected the failed writes while acquisition continued. Successful writes resumed after recovery. |
| MQTT broker failure | Monitoring detected broker failure. Publication resumed automatically when the broker became available again. |
| Dashboard | The operator visually verified the dashboard, environmental source attribution and recent analytics in hardware mode. |

## Pending NP-14 validation

During [end-to-end validation](https://github.com/KevinSaurel/NaturePath/issues/14):

- Record the CPU utilisation percentage from the health endpoint and the percentage derived from Raspberry Pi OS CPU tick deltas over the same sampling interval.
- During each controlled failure (SQLite writes and MQTT broker), press the visitor button and record the physical LCD, LED bar and buzzer response.
