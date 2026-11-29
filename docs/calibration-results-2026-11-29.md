# Real calibration evidence — issue #7

The operator reported a satisfactory external review of the 29 November 2026
calibration and approved publication. Final team approval of the MVP decisions
is pending in the pull request.
Scope: [#7](https://github.com/KevinSaurel/NaturePath/issues/7) only. No acquisition,
classifier, persistence or visitor-feedback implementation is included.

## Provenance and reproduction

The original `data/calibration/hardware/` files were read without modification.
Eleven hardware-labelled captures contain 320 observations from 29 November:
30 per batch except the ambient batch (20). This is saved experimental evidence;
the analyst did not witness the physical procedure or activate hardware.

- [Raw capture export](evidence/np-07/captures.json): complete original records,
  including notes, wiring, timestamps and samples. Summaries were recomputed and
  verified against the originals (tolerance 1e-12).
- [CSV readings](evidence/np-07/readings.csv): 320 rows, unchanged sample values;
  blank sensor-specific columns mean not applicable, not zero.
- [Profile snapshot](evidence/np-07/profile.json): original profile content,
  saved at `2026-11-29T21:27:23.045876+00:00`, with original capture references.
- [Analysis and SHA-256 manifest](evidence/np-07/analysis.json): per-batch statistics,
  source-file hashes, separately recomputed angles and explicit limitations.
- [Operator clarifications](evidence/np-07/operator-clarifications.json): subsequent
  operator statements, linked to capture IDs and the exact original-file hashes.
  These statements supplement the records; they do not edit or replace raw notes.

All exports are hardware-only. The versioned export directory is outside ignored
`data/`; no change to the ignore rules or original records is needed. Original
Spanish notes remain verbatim as evidence. SHA-256 proves byte agreement with this
snapshot, not who collected a sample or whether a physical label was correct.

Reproduce from the repository root, with the existing project environment:

```bash
.venv/bin/python -m naturepath.calibration_evidence --operator-context docs/evidence/np-07/operator-clarifications.json
.venv/bin/python -m unittest discover -s tests -v
git diff --check
```

The offline exporter rejects simulation/wiring mismatches, invalid sample order,
non-finite observations, summary discrepancies and a profile differing from the
latest references. It refuses outputs within or above the source directory. It
never constructs a hardware adapter. Identical inputs produce identical exports.
Tests reconstruct the sources from the versioned exports, so CI needs no ignored
hardware files. No new dependency is required.

Analysis schema version 2 derives batch counts per sensor/label/nominal angle and
lists the IDs whose stored angles match default zero. Its conditional warnings
update with the input data. The remaining generic limitations describe what this
analysis can establish. Soil setup, angle methods and ambient-reference limitations
are explicitly scoped to this session in the operator supplement, rather than
hard-coded into the exporter. `--operator-context` is optional and explicit; the
exporter rejects a supplement whose source manifest differs, including after a new
capture is added. Omit it for a new dataset or supply newly reviewed context;
do not silently carry these operator statements into future sessions.

## Setup and repeatability evidence

Saved wiring: moisture A0/channel 0; water A2/channel 2; ambient D5/BCM 5;
accelerometer I2C address 76 (`0x4C`); HAT ADC `0x08` per existing hardware setup.
All captures match the workbench wiring constant. This records configured wiring,
not a new physical wiring inspection.

Soil notes describe a pot with damp soil, a nominally dry pot that still contains
some moisture, and a very wet sample ("Con mucho agua"). The operator subsequently
confirmed that the same type of soil was used for all three conditions. The exact
soil type, insertion depth, compaction and equilibration remain unspecified.

Both water notes originally say "Poca agua". The operator confirms that the sensor
was completely dry for `dry` and wet for `wet`; the contradictory `dry` note was a
human data-entry error. This resolves the earlier report's uncertainty about the
dry control through operator testimony. The original note remains unchanged.

The operator confirms that 0° used a level surface and 90° used a right angle.
The nominal 10°, 30° and 45° references were visually estimated without a reference
instrument. These subsequent statements clarify the incomplete original notes;
none supplies a quantified reference uncertainty or instrument calibration.

With these operator clarifications, the separated soil/water ranges and geometric
zero reference are sufficient as **initial experimental calibration for the MVP**.
They do not constitute scientific validation or demonstrate independent
reproducibility. This is the accepted experimental scope for these local artifacts,
not a change to the live issue criteria or permission to close the issue.

Each condition has one batch. Approximately 16–16.5 seconds of readings per
30-sample batch demonstrate only short-term within-batch variation; the ambient
batch spans 64.46 seconds. No independent repositioning/reinsertion or between-day
repeats exist. Serial samples must not be treated as independent trials, accuracy
confidence intervals or field validation. Failed attempts/error rates cannot be
inferred from successful saved batches.

## Expected and observed analog references

Expected: distinguishable ordered ranges for each labelled condition. Standard
deviations below use the population definition, matching the workbench.

| Sensor / label | n | Raw min–max | Mean | Median | Population SD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Soil dry | 30 | 895–1004 | 924.633 | 916.5 | 27.462 |
| Soil damp | 30 | 1988–2092 | 2053.700 | 2060.5 | 30.689 |
| Soil wet | 30 | 2589–2646 | 2617.133 | 2616.5 | 14.396 |
| Water dry label | 30 | 2328–3156 | 2662.767 | 2649.0 | 163.808 |
| Water wet label | 30 | 276–353 | 320.400 | 323.5 | 23.484 |

Observed: soil increases with wetness; water decreases. No captured ranges overlap.
Soil gaps are 984 raw counts (1004→1988) and 497 (2092→2589); the water gap is
1975 (353→2328). The saved provisional boundaries are midpoints of neighbouring
range edges, not midpoints of means:

- Soil: `(1004 + 1988) / 2 = 1496.0`; `(2092 + 2589) / 2 = 2340.5`.
- Water: `(2328 + 353) / 2 = 1340.5`, with opposite polarity to soil.

All captured analog samples fall on the corresponding side of these cutoffs.
That is resubstitution on the calibration data, not independent predictive accuracy.
Water's operator-confirmed dry batch has substantial spread. Its physical label is
clarified, but the spread still limits inference from one batch. These cutoffs are
initial experimental soil/water references for this setup, not independently
validated field or trail-condition thresholds. Millivolt samples are preserved separately;
the adapter reads ADC raw and voltage separately, so do not force exact per-row
conversion agreement. Raw ADC readings or voltage percentages are **not volumetric
soil water content**; no soil water percentage conversion is established.

## Inclination and ambient observations

Expected: an immobile level reference and comparison with the entered nominal
angles, whose reference methods are now clarified above. The mean level vector is
`[0.0875136740115643, -0.04688232536333802,
1.068917018284107]` g. Its magnitude is approximately 1.074 g; maximum axis SD is
0.036315 g. It passes the existing provisional checks (0.8 < magnitude < 1.2 g,
axis SD <= 0.05 g). This establishes a usable experimental zero, not sensor accuracy.

Every stored `tilt_deg` exactly matches the angle to the default `(0,0,1)` vector
under the current calculation. The profile was saved after all captures. Records
do not store which reference was active; this numerical match supports describing
the stored values as default-zero results, not as checks using the final zero.

The following offline derivation uses the final saved vector for each sample,
`acos(dot(v, reference) / (norm(v) * norm(reference)))`, in degrees. These are
derived values, not new measurements or replacements for stored angles.

| Entered nominal angle | Stored mean ± SD (°) | Stored mean minus nominal (°) | Final-zero mean ± SD (°) | Final-zero mean minus nominal (°) |
| ---: | ---: | ---: | ---: | ---: |
| Level (0) | 5.628 ± 1.675 | +5.628 | 2.140 ± 1.384 | +2.140 |
| 10 | 12.681 ± 1.618 | +2.681 | 7.696 ± 1.603 | -2.304 |
| 30 | 30.295 ± 2.145 | +0.295 | 34.781 ± 2.172 | +4.781 |
| 45 | 42.580 ± 1.747 | -2.420 | 47.158 ± 1.735 | +2.158 |
| 90 | 86.526 ± 2.431 | -3.474 | 90.982 ± 2.412 | +0.982 |

The 10°/30°/45° differences include unknown visual-estimation error; in particular,
the +4.781° difference at nominal 30° cannot be attributed to sensor error. The
0°/90° setups are geometric checks without quantified uncertainty. The existing
JSON keys `stored_mean_error_deg` and `recomputed_mean_error_deg` retain the
arithmetic definition mean minus entered nominal value; they are not estimates
of sensor accuracy. No original angle or calculated value has been changed.

No acceptance tolerance was specified or retrospectively invented. The level
batch used to calculate its own zero is not independent validation. Quantisation,
motion and mounting can affect angles. Inclination is unsigned relative to the
mounting reference, not signed trail grade. No scale correction, slope hazard
boundary or fit is justified by these observations. Instrumented checks after
applying the zero, with fixed mounting, would be needed to make stronger accuracy
claims; they are not claimed by the initial MVP calibration.

Ambient: 20 observations, temperature 20.6–20.7 °C (mean 20.69, SD 0.03), humidity
48% RH throughout (SD 0). The note reports qualitative agreement with a household
thermometer indoors. No paired reference readings, humidity reference, traceability
or accuracy estimate exists. Constant humidity is not proof of either a fault or
precision. No environmental cutoffs or correction factors are derived.

## Profile handoff for issue #9

This prepares data and a consumption contract only; #9 has not been started.
Use `evidence/np-07/profile.json` together with this report and `analysis.json`.
Identify this profile by its original UTC creation timestamp plus the SHA-256 in
the manifest; `analysis.json` has schema version 2. Preserve capture IDs and
profile identity with any later results. `pending: []` means that the builder found
all numerical reference groups; it does **not** mean physical validation is complete.

The snapshot retains the existing workbench schema: `mode`, `wiring`, `sensors`,
`pending`; each analog sensor has ordered `labels`, `raw_increases_with_wetness`,
`boundaries_raw` and `capture_ids`. Accelerometer has `reference_g`, `capture_id`
and a zero-only warning. Environment is intentionally absent from calibration rules.

Proposed deterministic interpretation for a later consumer, requiring review:

| Input | Experimental reference category |
| --- | --- |
| Soil raw < 1496 | dry |
| 1496 <= soil raw < 2340.5 | damp |
| Soil raw >= 2340.5 | wet |
| Water raw <= 1340.5 | wet label |
| Water raw > 1340.5 | dry label |

Exact-boundary tie choices above assign the wetter category; no boundary was
physically tested. The workbench profile itself does not define equality policy.
The gaps and values outside observed ranges are unvalidated extrapolation. A later
consumer must expose this limitation and preserve sensor availability/quality;
missing or invalid mandatory data must never become `good`. Categories above are
sensor references, not `good`/`caution`/`poor` decisions. #9 must separately agree
classification, mandatory sensors, range checks, freshness and hysteresis; no such
runtime rules are introduced here. Water dry/wet labels are now confirmed by the
operator; thresholds remain provisional. Carry the operator supplement alongside
the analysis so the correction and visual-angle limitations remain visible.
Do not use stored angle means to validate runtime angles calculated with the final
zero. No extra captures are required solely to resolve the corrected water note.

## Acceptance criteria and remaining actions

| Issue #7 requirement | Evidence / current status |
| --- | --- |
| Real soil dry/damp/wet, water dry/wet, level and known angles | Soil and water states confirmed by the operator; level and right-angle setups documented. Intermediate angles are visual estimates. Sufficient for initial experimental MVP calibration; team must decide whether the known-angle wording requires instrumented checks before closure. |
| Export readings and document thresholds/limitations | CSV, full JSON, profile, manifest, operator supplement and report prepared. Verified in the accompanying exports. |
| Do not equate ADC percentage with soil water content | Explicit distinction above; no conversion added. Satisfied. |
| Setup and repeatability documented; missing/overlapping ranges not called calibrated | Operator setup and remaining gaps documented; no overlaps. Short-term variation is documented; independent reproducibility is not demonstrated. Team decision needed on repeatability acceptance for initial MVP scope. |
| Profile usable by #9; separate real/simulated | Existing profile schema reproduced; hardware-only exports and usage contract prepared. Satisfied as a data handoff; no #9 implementation started. |
| Evidence linked, committed and reviewed before closing | Evidence linked below and in the PR. External review was satisfactory. Final team PR review is pending. |

The operator proposes the following decisions for final team approval in the PR.

1. Accept the level and right-angle setups and the visually estimated intermediate
   angles as initial experimental references for the MVP.
2. Accept the measurements for the MVP with the documented within-batch variation.
   Independent reproducibility remains unverified.
3. Assign a reading exactly equal to a threshold to the wetter category.
4. Keep all thresholds experimental and specific to this setup.

## Live coordination and verification

On 29 November, the connector verified #7 open, P0, assigned to KevinSaurel and
hugoArenaza-deusto, with no comments. Authenticated `gh` verified milestone Sprint 2
(17 November–3 December), dependency #6 closed, and the linked
[Project](https://github.com/users/KevinSaurel/projects/2) owned by KevinSaurel:
`Nature Path-iotFinalProject`, Status `In Progress`, Priority `P0`, Sprint `Sprint 2`.
Project field definitions were also read. This supersedes the older local statement
that Project access was unverified. No remote metadata was changed.

Validation: 27 unit/integration tests passed (20 existing calibration tests and
7 evidence tests). Checks cover byte-preserved source files, original-file
hash reconstruction, every CSV sample value, deterministic reruns, saved-profile
agreement, default-zero versus final-zero angle derivations and rejection of
simulation, malformed timestamps, summary corruption and profile drift.
Additional regressions cover dynamically updated warnings after new batches or
changed angle values, explicit operator-context loading, rejection of context for
a different source snapshot, and deterministic context-aware exports.
`git diff --check` passed. No live hardware tests were run.
