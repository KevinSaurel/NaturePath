# Experimental Local Trail Condition Index (LTCI)

The stateless classifier in `naturepath.classification` evaluates one
[acquisition v1 sample](acquisition.md) against one experimental calibration
profile. Its integer score is an ordinal severity from 0 to 4. It provides
neither a probability nor a percentage. The index provides no safety
certification or accessibility guarantee.

## Recorded global trail condition

One station captures five illustrative route points sequentially. Once all five
have a saved valid LTCI, GTCI is their maximum and uses the same v1.2 state
mapping. With missing points, the global score is null. Any recorded poor point
makes the partial state poor, otherwise it is unavailable. The worst known score
is null until the first capture. First poor, caution and unknown refer to
distance along the route from the entrance. These observations describe point
coverage. Unmeasured segments have no assessment. The original sensor deadline
controls eligibility at capture time. Saved results keep their original times
across later live readings and restarts. See the [operator and API contract](storage-api.md#recorded-trail-api-for-np-21).

## Factors and scoring

Load the [real #7 profile](../evidence/np-07/profile.json). It was created at
`2026-11-29T21:27:23.045876+00:00` and is identified by SHA-256
`ba08a016481fe9d01aaf4ee81a00397b999297239e89a65afecb149b8ebd38a7`.
See the [calibration report](../evidence/np-07/calibration-results-2026-11-29.md) for capture
provenance and how the boundaries were derived. Runtime soil and water
thresholds come from the selected profile. The values below describe this
particular profile.

| Factor | Accepted input and condition | Severity |
| --- | --- | --- |
| Soil moisture | Raw < 1496: `DRY` | M = 0 |
| | 1496 ≤ raw < 2340.5: `DAMP` | M = 1 |
| | Raw ≥ 2340.5: `WET` | M = 2 |
| Surface water | Raw > 1340.5: `NOT_DETECTED` | W = 0 |
| | Raw ≤ 1340.5: `DETECTED` | W = 1 |
| Inclination | 0 ≤ angle < 4°: `LOW` | S = 0 |
| | 4° ≤ angle < 7°: `MODERATE` | S = 1 |
| | 7° ≤ angle < 10°: `HIGH` | S = 2 |
| | 10° ≤ angle ≤ 180°: `VERY_HIGH` | S = 3 |

Both ADC threshold ties go to the wetter category. The classifier uses the
angle recomputed from the axes and the applied level vector. The inclination
thresholds are configurable experimental heuristics.

The base severity is **B = max(M, 2 × W, S)**. The six rules are independent.
A rule contributes zero when its predicate is false.

| Rule | Predicate | Severity when active |
| --- | --- | --- |
| R1 | M ≥ 1 and S ≥ 1 | 2 |
| R2 | M = 2 and S ≥ 1 | 3 |
| R3 | W = 1 and S ≥ 1 | 3 |
| R4 | M ≥ 1 and S ≥ 2 | 3 |
| R5 | (M = 2 or W = 1) and S ≥ 2 | 4 |
| R6 | M ≥ 1 and S = 3 | 4 |

**LTCI = max(B, R1, R2, R3, R4, R5, R6)**. Scores 0–1 map to `good`, 2 to
`caution`, 3–4 to `poor`, and a null score to `unavailable`. Slightly damp,
level terrain without surface water receives score 1 and maps to `good`. Every factor
can maintain or increase severity as it worsens. Each rule predicate is
monotone over the allowed severities, including R6 because 3 is the highest S.
The maximum therefore cannot fall when any factor worsens.

| Soil | Surface water | S = 0 | S = 1 | S = 2 | S = 3 |
| --- | --- | ---: | ---: | ---: | ---: |
| DRY | NOT_DETECTED | 0 | 1 | 2 | 3 |
| DRY | DETECTED | 2 | 3 | 4 | 4 |
| DAMP | NOT_DETECTED | 1 | 2 | 3 | 4 |
| DAMP | DETECTED | 2 | 3 | 4 | 4 |
| WET | NOT_DETECTED | 2 | 3 | 4 | 4 |
| WET | DETECTED | 2 | 3 | 4 | 4 |

Independent expected values in the tests cover all 24 cases and all 156
distinct componentwise comparable pairs. The observed distribution was
3 good, 6 caution and 15 poor, with zero monotonicity violations.

The equivalent numerical expression is **LTCI = min(4, S + max(M, 2 × W))**.
For S = 0 all rules are inactive. For S = 1 or 2 the rule maximum adds one
or two to `max(M, 2 × W)` respectively. For S = 3 the result stays 3 when
both moisture and water have severity zero and reaches 4 otherwise. The
suite checks the expression independently against all 24 approved values.
Runtime rules remain explicit so each interaction can be explained. When
water is detected, `max(M, 2 × W)` is already 2 at every soil severity.
Soil moisture remains visible but cannot independently increase the score
in that case. This is an intentional experimental limitation of v1.

## Data quality and interpretation limits

- Required inputs are the soil and water raw ADC counts and calibrated
  inclination. Samples need schema v1, an explicit mode and a node ID.
  Mandatory records must be valid and fresh at publication, with the expected
  units, finite values and physically plausible acceleration.
  The classifier recomputes tilt from the validated axes and profile level
  vector with acquisition's `tilt_degrees`. It requires agreement with
  `calibrated_tilt_deg` within **0.000002° absolute**, a numerical allowance
  for floating-point calculation and serialization near the ends of the cosine
  range. The allowance represents no physical measurement uncertainty.
  The recomputed angle determines classification and threshold ties. The
  published angle is used only for the consistency check.
  Contradictions yield `CALIBRATED_TILT_CONTRADICTORY`. The button is outside
  the classifier's inputs.
- Pass an explicit UTC evaluation time as an ISO 8601 string. A measurement
  cannot be later than publication or evaluation. Set
  `IndexConfig(acquisition_interval_s=...)` from the trusted collector
  configuration or the archived run record. Use the five-second default only
  for collectors configured to run at that cadence. The supported range is
  0.001–86400 seconds. Every mandatory `max_age_s` must equal twice that
  interval. Impossible and inconsistent declarations produce
  `SENSOR_MAX_AGE_INVALID` or `SENSOR_MAX_AGE_MISMATCH`. Freshness runs from
  each original `measured_at`, including cached readings. Equality at the
  expiry is still valid at the wire's microsecond resolution.
- Profile validation checks a creation timestamp, compatible mode and configured
  wiring, complete sensor entries, ordered ADC thresholds with the expected
  polarity, capture IDs and a valid level vector. Its creation time must be at
  or before sample publication. The sample's applied level capture ID and vector
  must match. Acquisition v1 carries level-reference details and does not
  carry an analog profile hash, analog capture IDs, or independent proof of
  physical wiring. The result identifies the profile supplied to the classifier.
  Keep samples, collector configuration and exact profile bytes together.
- Use separate explicit profiles for hardware and simulation. Validate wiring and
  mounting physically before field use. The angle is unsigned and depends on a
  stationary accelerometer mounted relative to the monitored surface.
- The exact #7 profile hash selects the default interpretation domains, soil
  **895–2646** and water **276–3156** counts, inclusive. Other profiles require
  an explicit `AdcDomains(profile_sha256, soil_bands_raw, water_bands_raw)`
  passed as `IndexConfig(adc_domains=...)`. Supply the inclusive observed
  bands in ascending raw order (dry, damp, wet for soil and wet, dry for water).
  Domains span the first band's minimum through the last band's maximum.
  Each threshold must fall strictly in its corresponding gap. A missing
  declaration, conflicting #7 bands, hash mismatch or incoherent threshold
  prevents the analog factors from contributing to a score.
  Retain the supporting captures for other profiles. The configured bands
  are supplied by the caller and checked for coherence against that profile.
- For the exact #7 profile, water above 3156 through the hardware ADC maximum
  of 4095 is accepted as `NOT_DETECTED` with `calibration_support: extrapolated`
  and reason `SURFACE_WATER_EXTRAPOLATED`. The operator confirmed that the
  water sensor was completely dry during the #9 capture at 3239–3256.
  The extension to the hardware maximum is experimental. The lower bound
  of 276, the 1340.5 threshold and all quality checks still apply.
- Other values outside the selected domains produce `OUTSIDE_CALIBRATED_DOMAIN`.
  Soil zero is always rejected, including with wider configured domains,
  because the operator observed zero with the probe in air. The conservative
  domains may reject legitimate readings, including wetter conditions.
  ADC counts do not measure volumetric soil moisture.
- Analog results report `calibration_support` as `observed_band` for values
  inside an inclusive reference band and `interpolated` for values in the
  gaps. An interpolation also adds `SOIL_MOISTURE_INTERPOLATED` or
  `SURFACE_WATER_INTERPOLATED`. These labels describe the available evidence
  without changing severities. An observed band is the min–max range of a
  reference batch. It does not imply that every count was measured.
- Temperature in °C and humidity in %RH remain context. The ambient ranges
  match the acquisition driver (0–50 °C and 0–100% RH). Ambient failures are
  exposed in quality metadata without changing the score or state. The
  classifier has no history or hysteresis.

| #7 bands in increasing raw order | Observed counts |
| --- | --- |
| Soil dry, damp, wet | 895–1004, 1988–2092, 2589–2646 |
| Water detected, absent | 276–353, 2328–3156 |

Invalid configuration shapes or cadence raise `ValueError` on construction.
Pass the same profile and configuration when reproducing a decision.

### Variability in the calibration data

Recalculating each angle against the final saved level vector from the original
[#7 axes](../evidence/np-07/readings.csv) gives 28 LOW and 2 MODERATE readings in
the 30-observation level batch. The nominal 10° batch gives 9 MODERATE,
18 HIGH and 3 VERY_HIGH readings. A regression independently verifies these
counts with the cross product and dot product. The level batch supplied the
reference vector itself and successive readings share the same setup. The 10°
reference was estimated visually. These counts describe those two batches and
establish neither measurement accuracy nor independent error rates.

## Result and integration

`classify(sample, profile, *, evaluated_at, config=IndexConfig())` returns a
JSON-ready dictionary. `load_calibration_profile(path)` reads the #7 format
once and retains an explicit diagnostic if the file is absent, unreadable or
invalid. The classifier reads no files, clocks or devices.

| Field | Contract |
| --- | --- |
| `schema_version`, `algorithm_version`, `experimental` | `1`, `"ltci-v1.2"`, `true`. Version 1.2 maps score 1 to `good`. |
| `node_id`, `sample_timestamp`, `evaluated_at`, `mode` | Original identity and timestamps plus the explicit evaluation time. Invalid or absent fields are null. Mode is `hardware` or `simulation`. |
| `valid_until` | Inclusive earliest UTC expiry of the three original mandatory observations for a scored result. Null for `unavailable`. |
| `calibration_profile` | `created_at`, `sha256`, `mode` and `level_capture_id`, when known. SHA-256 covers exact profile bytes. |
| `score`, `state` | Integer severity (0–4) or null. States are lowercase strings compatible with #12. |
| `factors` | `soil_moisture`, `surface_water` and `inclination`. Each usable factor exposes `condition`, `severity` and `raw` or the recomputed `calibrated_tilt_deg`. Usable ADC factors include `calibration_support`. Unusable factors are null. |
| `base_severity`, `triggered_rules` | Base severity and list of active rule IDs with severity and reason code. A partial decision has null base, null score and an empty rule list. |
| `reason_codes` | Stable, deduplicated codes for sample errors, mandatory factor conditions/failures and active interactions. Examples include `SENSOR_STALE`, `CALIBRATION_MODE_MISMATCH`, `LEVEL_REFERENCE_MISMATCH`, `INCLINATION_VERY_HIGH` and `WET_WITH_MODERATE_OR_STEEPER_TILT`. |
| `data_quality` | `mandatory_valid`, `inputs` (code or null per checked factor or ambient field) and stable `limitations` codes. For a rejected sample envelope, individual sensors may be unchecked. |
| `ambient`, `config` | Nullable `temperature_c` and `humidity_pct`. Configuration records trusted cadence, thresholds, ADC bands, observed domains, their source (`np-07` or `configured`), the requested profile hash, and the water extrapolation maximum when enabled. |

Persist the sample and result with their original timestamps (#10). Display
the mode, state, reasons and experimental limitations (#11). Reevaluate freshness
with the current UTC time when serving a stored result as a current condition.
### NP-12 integration

The current controller's `stale_after_s` starts from the time of
`update_condition`. Add an optional `valid_until` UTC deadline to
`update_condition` and store it with the state under the controller lock.
For classifier updates, a missing deadline on a scored result or a deadline
already passed must resolve to `unavailable`. In the independent feedback
loop, check the stored deadline with the current UTC time before processing
button feedback and rendering outputs, including cycles without a button
press or a new sample. Once current time exceeds `valid_until`, transition
to `unavailable` with a stale-data reason and update the visible feedback.
Any existing receipt-based timeout may expire earlier but cannot extend the
deadline. Keep the feedback loop active while visitor outputs remain in use
if acquisition stops, or clear the displayed condition on shutdown.

Use the shared device and I/O lock described in [acquisition](acquisition.md).
The callback below illustrates the implemented interface.

```python
from datetime import datetime, timezone

from naturepath.classification import IndexConfig, classify, load_calibration_profile

profile = load_calibration_profile("docs/evidence/np-07/profile.json")
config = IndexConfig(acquisition_interval_s=collector_interval)
lcd_reason = {"good": "Low severity", "caution": "Use caution",
              "poor": "High severity", "unavailable": "Data unavailable"}

def emit(sample):
    result = classify(sample, profile, config=config, evaluated_at=datetime.now(timezone.utc).isoformat())
    state = result["state"]
    controller.update_condition(state, reason=lcd_reason[state], valid_until=result["valid_until"])
```

With a ten-second limit and a water observation already nine seconds old,
the deadline is one second after evaluation. A controlled-clock test preserves
the state at that instant and yields `unavailable` after two seconds without a
new sample. It exercises the result contract and a reference check in software.
The controller is integrated. See [NP-12 evidence](../evidence/np-12/validation.md).

## Verification and historical evidence

From the repository root:

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
git diff --check
```

Reproduce the historical replay by evaluating each untouched
[#8 hardware sample](../evidence/np-08/pi-run.jsonl) at its publication time.
The command writes one full classification per input line. Set `samples` and
`results` to new paths when inspecting a fresh physical validation session.

```bash
samples=docs/evidence/np-08/pi-run.jsonl
results=$(mktemp /tmp/naturepath-tci-results-XXXXXX)
PYTHONPATH=src .venv/bin/python - "$samples" "$results" <<'PY'
import json
import sys
from collections import Counter
from naturepath.classification import IndexConfig, classify, load_calibration_profile

profile = load_calibration_profile("docs/evidence/np-07/profile.json")
config = IndexConfig(acquisition_interval_s=5)
counts = Counter()
with open(sys.argv[1]) as samples, open(sys.argv[2], "w") as results:
    for line in samples:
        sample = json.loads(line)
        result = classify(sample, profile, evaluated_at=sample["timestamp"], config=config)
        results.write(json.dumps(result, allow_nan=False) + "\n")
        counts[result["state"], result["score"]] += 1
print("Offline replay at original sample timestamps:", dict(counts))
print("Results:", sys.argv[2])
PY
```

| Historical observation, 29 November 2026 | Offline outcome |
| --- | --- |
| 36 complete wire records from 22:24:27.582500 to 22:27:22.464121 UTC | 36 `unavailable`, all scores null |
| Soil raw 0 with the probe in air, as reported by the operator | `OUTSIDE_CALIBRATED_DOMAIN` for soil in every sample |
| Water 2564–2720 counts; calibrated tilt 14.21–23.00° | `SURFACE_WATER_NOT_DETECTED` and `INCLINATION_VERY_HIGH` retained in every sample |
| Two DHT checksum errors | Ambient context unavailable in those two records |

The replay uses the real profile loaded by #8. The separate #7 captures
provide calibration provenance. Complete #8 records keep the original
observations made together in each poll. Automated decision scenarios use
explicit synthetic samples and a simulation profile.

### Short Pi run and representative scenarios

The [30-second #9 hardware run](../evidence/np-09/README.md) recorded six frames
with the actual #7 profile. Soil was DAMP and inclination was LOW throughout.
Surface water ADC was 3239–3256, above the calibrated maximum of 3156.
The original classifier returned `unavailable` for all six. The v1.1 replay
introduced dry-water extrapolation and yielded score 1 (`caution`) for each
frame. The v1.2 replay at the same evaluation timestamps gives score 1
(`good`) in all six. Each version's results are preserved.
See the [version 1.2 replay record](../evidence/np-09/replay-ltci-v1.2.md).

Use the #7 wiring, substrate, insertion depth and fixed sensor mounting.
Keep electronics dry and power off before any wiring changes. Use a stable
support and angle reference. Let the readings stabilise. Each run records
several frames, with all sensors read in sequence during each poll under
the same physical conditions.
Where practical, repeat each setup in a separate run with a fresh probe
reinsertion. Record the setup and reinsertion ID, nominal angle and reference
method. Several observations during one insertion are consecutive readings.
See the [#7 setup](../evidence/np-07/calibration-results-2026-11-29.md#setup-and-repeatability-evidence).

| Run label | Physical setup and expected measured categories | Expected result when categories match |
| --- | --- | --- |
| `dry-level` | Dry soil, no surface water, level (M=0, W=0, S=0) | 0 `good` |
| `damp-level` | Damp soil, no surface water, level (M=1, W=0, S=0) | 1 `good` |
| `wet-moderate` | Wet soil at about 5° (M=2, S=1, either W) | 3 `poor` |
| `water-high` | Surface water at about 8° (W=1, S=2, any valid M) | 4 `poor` |
| `wet-water-level` | Wet soil, surface water, level (M=2, W=1, S=0) | 2 `caution` |
| `dry-very-high` | Dry soil, no surface water, ≥10° (M=0, W=0, S=3) | 3 `poor` |
| `probe-air` | Probe without contact, with soil ADC 0 or another out-of-domain value | null `unavailable`, `OUTSIDE_CALIBRATED_DOMAIN` |

Use the decision matrix for different measured categories and the validity
rules for missing or rejected inputs. A probe without contact can only
be identified by this policy when its value is rejected. Record mismatches
between the setup and the measured factors. Preserve every frame.

Run the block in Bash on the Pi once per setup and repeat. If the
[ownership preflight](acquisition.md#real-pi-check-and-three-minute-run) lists
a process or handle, coordinate with its owner before proceeding.
Prepare the setup once ownership is clear, then enter the requested labels
and notes. The collector takes its normal lease and exits after 20 seconds.

```bash
(
  set -eu
  cd ~/NaturePath
  sudo -v
  test -c /dev/i2c-1
  preflight() {
    if pgrep -af '^([^ ]*/)?python[^ ]* -m naturepath\.(acquisition|calibration)'; then exit 1; fi
    if sudo fuser -v /dev/i2c-1 /dev/gpiochip* /dev/gpiomem*; then exit 1; fi
  }
  preflight
  read -r -p 'Prepared, stable scenario label: ' scenario
  case "$scenario" in
    dry-level|damp-level|wet-moderate|water-high|wet-water-level|dry-very-high|probe-air) ;;
    *) exit 2 ;;
  esac
  read -r -p 'Setup, nominal angle and method, conditions, reinsertion ID: ' notes
  preflight
  run_dir=$(mktemp -d "/tmp/naturepath-np09-$scenario-XXXXXX")
  printf '%s\n' "$run_dir"
  profile=docs/evidence/np-07/profile.json
  {
    date -u '+%Y-%m-%dT%H:%M:%SZ'
    printf 'Scenario: %s\nNotes: %s\nInterval: 5 s\n' "$scenario" "$notes"
    sha256sum "$profile"
  } > "$run_dir/operator-notes.txt"
  PYTHONPATH=src timeout --foreground --preserve-status --signal=TERM 20s \
    .venv/bin/python -m naturepath.acquisition --node-id naturepath-pi5 \
    --interval 5 --profile "$profile" \
    > "$run_dir/samples.jsonl" 2> "$run_dir/stderr.log"
  wc -l "$run_dir/samples.jsonl"
  cat "$run_dir/stderr.log"
)
```

Replay each `samples.jsonl` at its original timestamps with the command above.
Set `samples` to the run's JSONL and `results` to a JSONL file in its run
directory. Keep the raw observations, timestamped classification JSONL
(including profile identity and reason codes), stderr and notes together.
Append deviations from the expected categories, score or reasons to the notes.
Commit and PR review remain pending.
