# NP-21 backoffice validation

The three captures show Firefox rendering the Flask dashboard on 11 December
2026 with a temporary SQLite database and NaturePath's simulation hardware.
The validation drove the simulator through its default inputs, then a wet,
submerged, inclined case and a moderate-inclination case. The collector sampled
and classified each case through its normal path. Flask supplied every displayed
reading, timestamp, resource observation and score.

| View | Browser capture | What to check |
|---|---|---|
| Trail overview | [PNG](trail-overview.png) | All five captures, the first poor point at 310 m, and the difference between the recorded Poor and live Caution conditions. |
| Station monitoring | [PNG](station-monitoring.png) | Paired current readings and reasons, the LTCI step chart across 100 stored cycles, and the condition distribution. |
| System health | [PNG](system-health.png) | Simulation host metrics, active acquisition with unknown process status, healthy SQLite writes and disabled MQTT. |

Compared with the issue references, the layout uses the same navigation, card
hierarchy, light borders, green accents and trail orientation. The dashboard
shows generic point labels, integer severity, ADC counts, an acquisition-time
axis, one selected chart variable and the service states reported by the host.
The action row follows the API's save/replace and reset workflow. Firmware
feedback remains initiated by the physical button.

## What ran

- Firefox exercised the default map with only local assets, keyboard selection,
  pan and zoom, and automatic refresh with the viewport and selection preserved.
  Firefox also loaded real OpenStreetMap tiles, retained the geographic zoom
  across a poll and restored the illustrated map after a controlled tile error.
- The browser saved all five points, replaced a capture at the same point,
  replaced a Good capture with a Poor one and observed the GTCI change, cancelled
  a reset, and then confirmed reset. The confirmed reset returned all five
  points to Unknown. API reads verified the recorded state.
- The browser opened each of the six charts and checked the soil thresholds.
  Stopping the collector surfaced stale acquisition and eventually stale
  environmental readings. Partial and full request outages cleared the affected
  values. A 390 px viewport had no horizontal page overflow.
- The Python suite passed 128 tests, including integration with a local
  Mosquitto broker. Node passed four dashboard regressions. The OpenAPI check
  validated 73 responses, all 11 routes and all 38 operation/status examples.

## Repeat locally

From the repository root, use the [simulation setup](../../guides/development.md#run-in-simulation).
For isolated state, set `NATUREPATH_DB_PATH` to the same unused path in both
terminals before starting the collector and API. Open the dashboard, select a
point and wait for a fresh sample before saving. Repeat for all points, then
capture a newer sample at an already recorded point. Verify the summary and
confirm reset. Open Station monitoring and cycle through the chart variables.
Stop the collector while keeping Flask running to verify data expiration in
Station monitoring and System health.

The physical Raspberry Pi demonstration and the mandatory teammate review of
[PR #41](https://github.com/KevinSaurel/NaturePath/pull/41) remain pending.
