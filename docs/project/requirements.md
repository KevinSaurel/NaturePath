# MVP requirements and academic scope

The academic baseline comes from sections 1.3, 5, 7 and 11.1 of the
[original proposal](challengeIoT_groupXX-1.pdf); [challenge.md](challenge.md)
is its searchable text. The table below distinguishes implementation from
evidence. Operator-reported Raspberry Pi results are linked to their reports and
are not represented as an independent reproduction by the documentation author.

## Proposal traceability

| ID | Proposal requirement | Current implementation and evidence |
| --- | --- | --- |
| R1 | Read soil moisture with Raspberry Pi 5 and Grove | Real soil captures are archived in [NP-07](../evidence/np-07/calibration-results-2026-11-29.md); raw ADC values are preserved. Calibration remains experimental. |
| R2 | Calculate an experimental `good`, `caution`, `poor` index | LTCI v1.2 is implemented with explicit `unavailable`, reasons, quality and freshness. See the [classifier contract](../reference/trail-condition-index.md). It is not a safety or accessibility guarantee. |
| R3 | LCD, LED and buzzer communicate the condition | Physical visitor feedback was operator-confirmed on the Pi. See [NP-23](../evidence/np-23/README.md), including the LCD backlight limitation. |
| R4 | Button requests information | Debounced button consultation and bounded outputs were operator-confirmed in [NP-23](../evidence/np-23/README.md). |
| R5 | HTTP/REST returns measurements as JSON | Versioned Flask routes and SQLite persistence were exercised on the Pi; see [NP-10](../evidence/np-10/README.md) and the [REST contract](../reference/storage-api.md#json-contract). See the [OpenAPI specification](../../openapi.yaml). |
| R6 | Dashboard shows measurements and current condition | The three-view backoffice is implemented, including point capture/reset. See [NP-21](../evidence/np-21/README.md) and operator-confirmed [NP-14](../evidence/np-14/README.md). |
| R7 | Handle invalid or absent data | Quality, freshness, explicit unavailable states and failure recovery are implemented and covered by tests. The classifier rejects the observed soil zero with the probe in air; see [LTCI limits](../reference/trail-condition-index.md#data-quality-and-interpretation-limits). |
| R8 | Demonstrate sensing, calculation, indicators and API/dashboard | The operator confirmed the integrated MVP in [NP-14](../evidence/np-14/README.md); individual reports preserve their original evidence and dates. |
| R9 | Persist and query SQLite history across restart | Persistence, API restart and history checks were operator-confirmed in [NP-10](../evidence/np-10/README.md); the recorded trail evidence also covers capture persistence/reset in [NP-23](../evidence/np-23/README.md). |

The project preserves raw values and units. ADC counts are not volumetric soil
water percentages. Thresholds remain experimental and specific to the captured
setup; the complete provenance and uncertainty discussion is in the
[calibration report](../evidence/np-07/calibration-results-2026-11-29.md).

## Extensions and current boundaries

Water, ambient temperature/humidity, inclination, Open-Meteo context and optional
local MQTT were added to the single-station implementation. MQTT is best-effort;
weather fallback does not replace the original sensor history or alter LTCI.
LoRaWAN, cloud infrastructure, solar power, distributed stations and learned
anomaly detection are outside the current implementation.

The five-point trail is a sequential single-station demonstration with
illustrative coordinates, not continuous route monitoring. Its map/capture
backoffice is implemented ([NP-21](../evidence/np-21/README.md)). The collector and API have independent systemd services, with an existing Mosquitto service ([NP-19](../evidence/np-19/README.md)). The default manual and autonomous demo modes share the recorded trail database.

## Final-project assessment traceability

| Section | Implemented scope / evidence |
| --- | --- |
| 2.1 Scope | Single-station MVP and sequential five-point demonstration; distributed deployment is future work. |
| 2.2 Sensors, actuators, analytics | [Hardware](../architecture/hardware.md), [indices](../reference/trail-condition-index.md), recent analytics and physical feedback. |
| 2.3 Storage and visualisation | SQLite history and three-view backoffice, JSON REST. |
| 2.4 Additional tools | Flask, Pi-compatible Grove setup, calibration workbench and local map UI. |
| 2.5 Communication | HTTP/REST and [MQTT with Mosquitto](../guides/mqtt.md). |
| 2.6 Documentation | README, repository references, OpenAPI, Swagger and separately published Wiki (publication to verify for submission). |
| 2.7 OS and resources | systemd, health metrics, threads, events, journal logs and shell scripts; [NP-19](../evidence/np-19/README.md). |
| 2.8 External data | [Open-Meteo](../reference/weather.md) and optional OpenStreetMap with illustrative offline map. |
| 2.9 Differentiation | Experimental LTCI/GTCI, calibrated sensing, point capture and on-demand inclusive feedback. |

See [NP-14](../evidence/np-14/README.md) for the integrated validation and [NP-22](https://github.com/KevinSaurel/NaturePath/issues/22) for release and submission. Optional future functionality is not claimed as implemented.

## Privacy and evaluation

The design uses no cameras, microphones or personal tracking. The proposal's
suggested 10-15-person comprehension/usefulness study and its 80% interpretation
and 70% positive-feedback targets have no results archived in this repository;
do not report them as met. The index offers environmental guidance only and
cannot guarantee trail safety or accessibility.
