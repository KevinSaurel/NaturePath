# NP-14 — Final MVP integration validation

Date: 11 December 2026. Target: Raspberry Pi 5, hardware mode, integrated MVP after PRs #41 and #42.

The station operator confirmed all validation checklist scenarios in [NP-14](https://github.com/KevinSaurel/NaturePath/issues/14). This is an operator-reported integration result, not a new independent reproduction or a numerical measurement log.

| Scenario | Reported result / supporting evidence |
| --- | --- |
| Acquisition, calibration and LTCI | Passed; [NP-07](../np-07/calibration-results-2026-11-29.md), [NP-09](../np-09/README.md) |
| Persistence, REST and analytics | Passed; [NP-10](../np-10/README.md), [NP-18](../np-18/README.md) |
| Five-point capture, replacement, reset and GTCI | Passed; [NP-23](../np-23/README.md), [NP-21](../np-21/README.md) |
| Physical button, LCD, LED bar and buzzer | Passed; [NP-12](../np-12/validation.md), [NP-23](../np-23/README.md) |
| Backoffice consistency and usability | Passed; [NP-21](../np-21/README.md) contains simulation screenshots |
| Open-Meteo fallback and local recovery | Passed; controlled DHT failure without disconnecting powered hardware; [NP-16](../np-16/README.md) |
| MQTT publication and broker recovery | Passed; [NP-17](../np-17/README.md) |
| systemd startup, shutdown and automatic recovery | Passed; [NP-19](../np-19/README.md) includes PID change and boot result |
| Graceful degradation and demonstration rehearsal | Confirmed in the issue checklist |

No blocking defects were reported by the operator. Earlier evidence is linked without changing its original dates or claiming fresh numerical results. The environmental indices remain experimental; the illustrative points do not establish continuous trail coverage. Final team approval, documentation publication and submission are tracked in [NP-22](https://github.com/KevinSaurel/NaturePath/issues/22).
