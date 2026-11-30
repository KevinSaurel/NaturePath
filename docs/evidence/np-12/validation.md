# NP-12 — Physical validation

Date: 2026-11-30
Operator: Hugo Arenaza
Hardware: Raspberry Pi 5 and Grove modules.

| Test | Result |
|---|---|
| Live acquisition and LTCI integration | PASS |
| GOOD: eight green segments | PASS |
| CAUTION: steady yellow | PASS |
| POOR: steady red | PASS |
| UNAVAILABLE: blinking yellow | PASS |
| LCD status messages | PASS |
| Button and acknowledgement LED | PASS |
| Buzzer feedback | PASS |
| Shutdown and output reset | PASS |

All four actuator states were manually injected.
Live sensor integration was checked separately.

Absolute deadline expiration was verified by automated tests.
These observations do not establish field classification accuracy
or quantified button latency.

The tested source files were compared against the local
working copy using SHA-256, with matching checksums.
