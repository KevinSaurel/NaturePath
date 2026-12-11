# NP-09 short hardware validation

The operator prepared one physical soil setup and confirmed the privileged
I2C/GPIO preflight found no owners. A process/device check immediately preceded
a 30-second Raspberry Pi run using the #8 collector, its normal hardware lease,
node `naturepath-pi5` and a 5-second interval. The collector exited 0 on SIGTERM
with empty stderr.

The six frames span 2026-11-30 13:26:37.573761–13:27:02.400357 UTC.
Each frame retains raw observations and the individual measurement timestamps
from one poll. The classifier evaluated each frame offline at its original
publication timestamp with the [actual #7 profile](../np-07/profile.json),
created at `2026-11-29T21:27:23.045876+00:00` (SHA-256
`ba08a016481fe9d01aaf4ee81a00397b999297239e89a65afecb149b8ebd38a7`).

| Observation | Range | LTCI factor |
| --- | --- | --- |
| Soil ADC | 2014–2023 counts | `DAMP` in all six frames |
| Surface water ADC | 3239–3256 counts | `OUTSIDE_CALIBRATED_DOMAIN` in all six, above the upper limit of 3156 |
| Recomputed inclination | 0.29–3.08° | `LOW` in all six frames |

All six results are `unavailable` with null scores and retain the valid soil
and tilt reasons. This validates hardware handling of an out-of-domain water
reading with soil within its calibrated domain. A live frame with a numerical
LTCI score remains unverified.

- [Original acquisition JSONL](samples.jsonl) SHA-256
  `a96e17468a991d117a57278ad0060391e4507521d34af6b64c833e4dd8872635`
- [Offline classification JSONL](classifications.jsonl) SHA-256
  `be78cf93f2dfc36bbaeb6b4280e32f7ea9aceb493691045dd74734c6719c9955`

To reproduce, use the [LTCI replay command](../../reference/trail-condition-index.md#verification-and-historical-evidence)
with `samples=docs/evidence/np-09/samples.jsonl` and a fresh output path.
