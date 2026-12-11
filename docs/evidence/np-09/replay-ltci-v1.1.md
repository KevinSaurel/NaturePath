# NP-09 offline replay with dry-water extrapolation

The operator subsequently confirmed that the water sensor was completely dry
during the [original hardware run](README.md). The approved LTCI v1.1 policy
treats water above 3156 through 4095 ADC as `NOT_DETECTED` with experimental
extrapolation, for the exact #7 calibration profile.

[Derived classifications](classifications-ltci-v1.1.jsonl) replay all six
[original acquisition frames](samples.jsonl) using the evaluation timestamps
from the [original classifications](classifications.jsonl), the five-second
acquisition interval, and the [actual #7 profile](../np-07/profile.json).
The trace retains the profile creation timestamp and SHA-256. The original run
files are unchanged. The replay added no physical measurements.

All six scores were **1 (`caution`)**, from DAMP soil, LOW inclination and
`NOT_DETECTED` water with `SURFACE_WATER_EXTRAPOLATED`.
The run sampled water values 3239–3256. The wider approved range up to 4095
remains an experimental extrapolation.

| File | SHA-256 |
| --- | --- |
| Original samples | `a96e17468a991d117a57278ad0060391e4507521d34af6b64c833e4dd8872635` |
| Original classifications | `be78cf93f2dfc36bbaeb6b4280e32f7ea9aceb493691045dd74734c6719c9955` |
| #7 profile | `ba08a016481fe9d01aaf4ee81a00397b999297239e89a65afecb149b8ebd38a7` |
| Derived classifications | `9c85aff164114de1bea6944358cc24b385ec0480d4d575fdd2eeaa4f05143ce2` |

The [replay command](../../reference/trail-condition-index.md#verification-and-historical-evidence)
reproduces these results with `samples=docs/evidence/np-09/samples.jsonl` and a
fresh output path. The six original evaluation timestamps equal their sample
publication timestamps.
