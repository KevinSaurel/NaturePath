# Evidence and limitations

Archived measurements and operator-reported Raspberry Pi runs document physical
behavior. Automated tests, replay and simulation cover software behavior under
controlled inputs.

| Evidence | What it documents |
| --- | --- |
| [NP-07 · Calibration](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-07/calibration-results-2026-11-29.md) | Labelled captures, raw data, profile and uncertainty |
| [NP-08 · Acquisition](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-08/pi-run.jsonl) | Raw samples from a three-minute Pi run |
| [NP-09 · Classifier](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-09/README.md) | Original sensor capture and versioned LTCI replay |
| [NP-10 · Persistence and REST](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-10/README.md) | Pi acquisition, persistence across restart and status access from the LAN |
| [NP-12 · Visitor feedback](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-12/validation.md) | Feedback checks and Pi observations |
| [NP-15 · OpenAPI](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-15/README.md) | All eleven operations and 72 schema-validated Flask responses in simulation |
| [NP-16 · Weather fallback](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-16/README.md) | Simulated responses and operator-reported fallback and recovery on the Pi |
| [NP-17 · MQTT](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-17/README.md) | Subscriber capture and operator-reported broker recovery |
| [NP-18 · System health and analytics](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-18/README.md) | Operator-reported Pi dashboard checks and SQLite and MQTT failure recovery |
| [NP-23 · Recorded trail](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-23/README.md) | Five-point captures, reset and operator-reported physical feedback |
| [NP-19 · systemd](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-19/README.md) | Operator-reported boot and process recovery |
| [NP-21 · Backoffice](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-21/README.md) | Three-view simulation/browser evidence |
| [NP-14 · Final integration](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-14/README.md) | Operator-confirmed end-to-end Raspberry Pi checks |

## What remains unverified

- **Calibration accuracy.** The session uses one batch per labelled condition,
  with no independent repeats across days. Intermediate angles were estimated
  visually and the ambient reference was informal. The thresholds are specific
  to the recorded setup and ADC counts do not measure volumetric soil moisture.
- **Trail coverage and visitor use.** The five locations are illustrative and
  leave the route between points unassessed. The index offers environmental
  guidance without certifying safety or accessibility. The proposed visitor
  comprehension and usefulness study has no archived results.
- **End-to-end operation.** The operator confirmed the complete integration and boot-time service recovery; an independent reproduction is not claimed. NP-18 records a qualitative
  comparison of Pi health readings. A numerical CPU utilisation comparison
  over the same sampling interval and physical feedback checks during its
  controlled failures remain unrecorded.
- **Hardware and network.** The LCD backlight may remain lit at idle. The
  dashboard targets a trusted local network. MQTT delivery is best-effort and
  weather fallback depends on provider availability.
