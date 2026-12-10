# NP-23 physical validation on Raspberry Pi 5

The operator confirmed that both revisions below passed independent static code
review and physical validation on one Raspberry Pi 5 on 2026-12-06. The
operator also reported the automated test totals and timings from the Pi.
Database warnings came from intentional negative test cases.

| Tested revision | Scope | Pi test results |
| --- | --- | --- |
| `4f0ff991e7d821525bec892138d631569514b32a` | Core capture, storage, GTCI and feedback | 107/107 passed in 3.215 s |
| `2c77a93ad8280a5770ff54fd1e1a8d7bb5b18b17` | Final on-demand visitor feedback | 108/108 passed in 3.180 s |

See the [trail tests](../../../tests/test_trail.py) and the [visitor feedback
integration tests](../../../tests/test_feedback_integration.py).

The revision diff confirms that the final feedback commit leaves the REST API,
storage, LTCI classification and GTCI modules untouched (`api.py`, `storage.py`,
`classification.py` and `trail.py`). The core results for captures, aggregation,
restart persistence and reset therefore apply to the final revision. The final
physical run covers the changed visitor interaction.

## Machine-generated evidence

These six original JSON responses come from the core hardware run.

| Files | Recorded result |
| --- | --- |
| [points-before.json](points-before.json), [summary-before.json](summary-before.json) | After recapturing Stream, all five points have distinct sample IDs. GTCI 2, `caution`, four good points and one caution. The first caution is Ridge at 480 m. |
| [points-good.json](points-good.json), [summary-good.json](summary-good.json) | Recapturing Ridge replaces its sample and preserves the other four captures. GTCI 1, `good`, five good points. |
| [reset.json](reset.json), [points-reset.json](points-reset.json) | Reset returns `unavailable`, null GTCI and 0/5 points. All five configured points remain, with null captures. |

## Operator-confirmed core results

| Check | Observation |
| --- | --- |
| Initial and partial coverage | The empty demo returned `unavailable`, null GTCI and 0/5 points. Capturing Entrance with LTCI 0 returned `unavailable` at 1/5. With partial coverage and a poor point, the global state was `poor` and GTCI was null. |
| Complete trail and recaptures | The first complete trail returned GTCI 3, `poor`, with three good points, one caution and one poor. Stream was the first poor point at 310 m. Recapturing Stream gave GTCI 2 with first caution at 480 m. Recapturing Ridge gave GTCI 1 with all five points good. |
| Restart | The operator compared point and summary responses before and after the process restart with `diff` and found them identical. |
| Rejected captures | Duplicate assignment, an unavailable sample and an expired valid sample each returned HTTP 409 with `sample_already_assigned`, `sample_unavailable` and `sample_expired`, respectively. Existing associations were preserved. |
| Reset and history | Reset returned `unavailable`, null GTCI and 0/5. The operator confirmed that all five samples associated immediately before reset remained in SQLite immediately afterwards. |
| Hardware and live mode | The operator verified the physical LCD, LED bar and buzzer and confirmed that the live-mode feedback regression passed. The classifier rejected soil moisture ADC readings of zero with the probe in air. Placing the probe in soil restored valid readings. |

## Operator-confirmed final visitor feedback

- At startup the actuator outputs were idle and the LCD character rows were blank.
- With no points recorded, a button press showed `unavailable`. Outputs returned
  to idle automatically after five seconds, and repeated presses reactivated them.
- Recording a poor point left the outputs idle. The next press displayed the
  recorded global condition and corresponding distance with LED and buzzer feedback.
- Demo mode displayed recorded GTCI. Dev mode provided the same on-demand
  interaction using the current local LTCI.

## Scope and limitations

One physical station reproduced conditions sequentially at five illustrative
logical points. Coordinates and distances are demonstration data. The GTCI
describes the recorded conditions at those points. See the [demonstration
workflow and API](../../reference/storage-api.md#demonstration-workflow). The NP-21
backoffice implementation is outside this validation.

The monochrome LCD driver can blank both character rows. The backlight may
remain lit while powered and physical backlight shutdown was unverified. The
final operator record covers startup and timed return to idle. Reset during an
active consultation and shutdown during a consultation have no recorded final
physical result. See the [hardware guide](../../architecture/hardware.md#on-demand-visitor-feedback).

The evidence bundle contains only the six JSON responses. The suite timings,
restart comparison, HTTP rejection results, post-reset SQLite check and final
actuator observations are operator-confirmed. Terminal logs, SQLite exports,
screenshots and video were unavailable for this report. Issue #29 remains open
through the team's PR review and merge.
