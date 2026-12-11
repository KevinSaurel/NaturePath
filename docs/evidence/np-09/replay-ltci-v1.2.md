# NP-09 offline replay with the v1.2 state mapping

The [v1.2 results](classifications-ltci-v1.2.jsonl) use the six
[original acquisition frames](samples.jsonl), their
[original evaluation timestamps](classifications.jsonl), the original
five-second acquisition interval and the [#7 profile](../np-07/profile.json).
No new hardware measurements were collected.

All six results are **score 1 (`good`)**. The score, factor categories, water
extrapolation, reasons and profile identity match the [v1.1 results](classifications-ltci-v1.1.jsonl).
Only the algorithm version and state label changed. The original and v1.1
results are preserved.

| File | SHA-256 |
| --- | --- |
| Original frames | `a96e17468a991d117a57278ad0060391e4507521d34af6b64c833e4dd8872635` |
| Original classifications | `be78cf93f2dfc36bbaeb6b4280e32f7ea9aceb493691045dd74734c6719c9955` |
| v1.1 classifications | `9c85aff164114de1bea6944358cc24b385ec0480d4d575fdd2eeaa4f05143ce2` |
| #7 profile | `ba08a016481fe9d01aaf4ee81a00397b999297239e89a65afecb149b8ebd38a7` |
| v1.2 classifications | `2d631795d05502bc737b69870674891e702a86585149c2031cb90c7b7b2fb6a8` |

Use the [replay command](../../reference/trail-condition-index.md#verification-and-historical-evidence)
with `samples=docs/evidence/np-09/samples.jsonl` and a fresh output path.
The original evaluation timestamps equal the original sample timestamps.
