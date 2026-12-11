# Current agent handoff context

Last updated: 11 December 2026 (UTC).

## Final documentation consolidation — 11 December 2026

As of reviewed `main` revision `98a8411`, PRs #41 and #42 are merged and only #22 remains open. NP-14's physical integration checklist was confirmed by the operator. The current README, architecture, development guide and Wiki source pages supersede the earlier pending-feature descriptions below. Final release checks, Wiki publication and ALUD submission are separate actions under #22. Historical entries below retain their original context.

## Final demonstration launcher — 11 December 2026 (UTC)

The local demo launcher now defaults to MQTT, reuses an existing MQTT broker
or starts Mosquitto on loopback, and shares publisher status with the API.
The [startup guide](guides/development.md#run-on-a-raspberry-pi) includes the
single-command Pi demonstration and isolated simulation rehearsal. NP-17 is
closed and Done in Sprint 3. NP-21 remains open and In Progress. The Linux
simulation launcher test covers real subscriber delivery, broker loss and
recovery, persistent history, and SIGINT with owned and reused brokers.
The physical launch on this revision and PR review remain pending.

## Issue #21 presentation and consistency follow-up — 11 December 2026 (UTC)

GitHub confirms issue #21 and PR #41 are open and have no comments recorded.
Project 2 lists NP-21 as In Progress, P0, Sprint 3, with all three team members
assigned. The issue lists NP-11, NP-16, NP-18, NP-19 and NP-23 as dependencies.
Project 2 returned NP-11, NP-16 and NP-18 as Done and NP-19 as In Progress.
NP-23 was absent from the returned Project items.

The three redesigned views, default local illustrated map, isolated OSM mode
and coherent REST snapshots are implemented on
`feat/np-21-multipoint-backoffice`. Paired station readings, trail coverage and
analytics use the updated [REST contract](reference/storage-api.md).
The [simulation report](evidence/np-21/README.md) records the Firefox captures,
workflow verification and automated checks. The user subsequently authorized committing and publishing the dashboard and
launcher updates to the existing PR branch. The physical Raspberry Pi demonstration
and mandatory teammate approval remain pending.

## Issue #21 multipoint backoffice implementation — 11 December 2026 (UTC)

Branch `feat/np-21-multipoint-backoffice` is rebased onto `origin/main` at
`03eab8d` (including Wiki final delivery revisions after PR #40). Issue #21 (`[NP-21] Implement trail map and multipoint demo
backoffice`) requirements and visual references were supplied via user-provided
screenshots (`Todo`, `P0`, Sprint 3, dependencies NP-11, NP-16, NP-18, NP-19,
NP-23; mandatory reviewer `@hugoArenaza-deusto`). Live GitHub Project v2 custom
fields and issue comments could not be read from this Windows session because
`gh` is not installed and no GitHub plugin is connected.

The backoffice in `src/naturepath/templates/monitoring.html`,
`src/naturepath/static/monitoring.css` and `src/naturepath/static/monitoring.js`
now provides three consistent views (`Trail overview`, `Station monitoring` and
`System health`), consuming the existing Flask API without duplicating backend
classification or aggregation logic. `Trail overview` integrates Leaflet +
OpenStreetMap with an automatic/toggleable offline SVG schematic and textual
point selector, side-by-side `Recorded capture` vs `Live preview` enforcing
matching `sample_id`, `Save capture` / `Replace capture` (`PUT
/api/v1/trail/points/{point_id}/capture`) and `Reset demo` confirmation (`POST
/api/v1/trail/reset`), omitting unsupported mockup controls (`Clear point`) and
never showing soil moisture as a percentage. `Station monitoring` presents live
LTCI factors, environmental provenance and a single 100-cycle chart container
with a 6-variable selector (`LTCI`, `Soil moisture`, `Surface water`,
`Inclination`, `Temperature`, `Relative humidity`) backed by `/api/v1/history`
and `/api/v1/analytics`. `System health` surfaces Raspberry Pi CPU/temp/RAM/disk
and uptime alongside service and environmental source states.

`node --check src/naturepath/static/monitoring.js`, all 2 tests in
`tests/monitoring_dashboard.cjs`, and a DOM ID cross-check (90 IDs, 0 missing)
passed on Windows (Node v24.11.0). The Python `unittest` suite (including
`tests/test_monitoring_dashboard.py`) did not run here because Python is not
installed in this Windows environment. Physical Raspberry Pi 5 demonstration,
hardware/UI screenshots, `unittest` verification and mandatory PR review by
`@hugoArenaza-deusto` remain pending; keep #21 open until completed.

## Issue #22 delivery documentation — 10 December 2026 (UTC)

Branch `docs/np-22-final-delivery` starts at verified GitHub main
`a6ccf87`, which includes merged PR #38 (OpenAPI) and PR #39 (Swagger UI).
This supersedes the earlier NP-15 publication and review status below.
GitHub shows #22 open with no comments and assigned to all three team members.
Project 2 lists In Progress, P0 and Sprint 3, matching the official milestone.
Formal blockers #5, #15 and #20 are closed. #14 remains open.

The root README links to the [documentation index](README.md) and
[development guide](guides/development.md). The old index URL still leads
to both the canonical index and the evidence section. The architecture
documents all Python modules and runtime entry points. The topic pages are
organized into architecture, guides, reference and project directories. The
calibration report is grouped with its NP-07 evidence. Repository links and
versioned Wiki references use the new paths. GitHub lists #20 Done,
but the unauthenticated Wiki URL redirects to the repository, so public Wiki
availability remains unverified. Project 2 reports private visibility. Team
review and release validation remain separate from this documentation change.

## Issue #15 REST contract — 10 December 2026 (UTC)

PR #37 merged at `0770994`. Branch `docs/np-15-openapi` documents the eleven
released operations against that baseline. The [contract checks and HTTP
evidence](evidence/np-15/README.md) use isolated simulation storage. Each route
has a verified success example in the revised reference. GitHub
shows #15 open with no comments, assigned to hugoArenaza-deusto. Project 2
lists In Progress, P1 and Sprint 3, matching the milestone. Its listed
dependencies #10 and #29 are closed. It blocks open issue #22. Local changes await authorization to commit
and publish, followed by PR review. NP-19 and NP-21 are separate workstreams.

## Issue #18 post-merge correction — 10 December 2026 (UTC)

PR #35 merged at `0921fcc`. The corrective branch
`fix/np-18-health-analytics` starts there. GitHub lists #18 closed and
Project 2 lists it Done, P1, Sprint 3. Issues #19, #21 and #15 are open and
In Progress in Sprint 3. The earlier #20 branch handoff below predates its
merge via PR #36.

NP-21 and NP-15 can use the [analytics](reference/storage-api.md#recent-analytics)
and [health](reference/storage-api.md#system-health) contracts. NP-19 supplies the
collector unit name and matching process environments. The API reports
process state, acquisition activity and persistence independently. The
dashboard distinguishes expired classifications and identifies weather
estimates per field.

The local Python suite passed all 126 tests, including Mosquitto recovery.
The Node rendering regression and syntax check passed. A Firefox simulation
exercised the six dashboard reads. The operator subsequently confirmed 126/126
tests on the Pi in `grove_env`, physical acquisition and valid LTCI, health
metrics consistent with Raspberry Pi OS, SQLite and MQTT failure detection
and recovery, and a visual check of the hardware dashboard, environmental
provenance and analytics. See the [Pi evidence](evidence/np-18/README.md).
The hardware-mode screenshot has not been supplied. NP-14 retains the exact
CPU utilisation comparison and physical actuator checks during both failures.
PR #37 is open for review.

## Issue #20 documentation consolidation — 9 December 2026 (UTC)

Branch `docs/np-20-documentation` starts from current `main` at `1e0a7f6`.
The public issue page was checked before work: #20 is open/Todo, P0, Sprint 3,
assigned to all three team members, has no visible comments or linked Project,
and blocks #22. The issue's Project fields could not be verified in this Windows
session: `gh` is not installed, the public Project endpoint returned 404, and the
integrated GitHub browser is signed out. Project status/priority/sprint are not
inferred from the issue state.

The root README, documentation index, architecture, requirements traceability,
hardware/calibration summaries, test guide and documentation conventions were
updated. The initial backlog and roadmap are explicitly historical. Concise Wiki
source pages are versioned in `docs/wiki/`. GitHub's repository API reports
`has_wiki: true`, but the Wiki has no first page or initialized `.wiki.git` remote;
the signed-out Wiki URL redirects to the repository. No Wiki content, branch or
PR has been published from this session.

The documentation link and anchor checks pass and editor diagnostics report no
errors for the changed Markdown. Application tests were not run for this
documentation-only change. Commit `e20d79d` was pushed to
`origin/docs/np-20-documentation`; GitHub returned the standard new-PR URL, but no
PR has been created. The Wiki push fails with `Repository not found` because its
first page has not been initialized; the integrated browser is signed out. The
three team reviews, independent teammate setup/run reproduction, Wiki publication
and PR review remain outstanding. Do not mark #20 Done before actual evidence is
recorded.

## Issue #17 optional MQTT publishing — 9 December 2026 (UTC)

Branch `feat/np-17-mqtt-telemetry` starts at main `9a55d7c`, which includes
merged NP-16 (PR #33), superseding the pending review handoff below.
Issue #17 is open with no comments, assigned to hugoArenaza-deusto. Its formal
blocker #8 is closed. Project KevinSaurel/2 lists In Progress, P1, Sprint 3,
matching the official milestone. The collector now offers opt-in, best-effort
MQTT cycles using the same UUID as SQLite history. The [MQTT guide](guides/mqtt.md)
records the local broker demonstration and Raspberry Pi procedure. On 9 December
the operator confirmed all 117 tests passed on the Pi, live telemetry with Flask
stopped, automatic broker reconnection and physical visitor feedback during
broker and persistence failures. See the [Pi validation report](evidence/np-17/README.md).
Independent PR review remains pending.

## Issue #16 environmental fallback — 9 December 2026 (UTC)

Branch `feat/np-16-open-meteo-fallback` starts at main `a3d4a6b`, including
merged NP-23. GitHub now shows #29 closed, superseding the earlier handoff.
Issue #16 is open, assigned to hugoArenaza-deusto, with no comments or formal
blocking links. Project KevinSaurel/2 lists In Progress, P1 and Sprint 3,
matching the official milestone. The guide references closed #8, #10 and #11.
Open #15 and #18 consume the [weather contract and evidence](reference/weather.md).
The API uses an on-demand cache with explicit station coordinates. The operator
confirmed DHT11 fallback and recovery on the Pi, continued acquisition and
physical visitor feedback, and 113 passing tests on 9 December. See the
[Pi validation report](evidence/np-16/README.md). Network failure has automated
coverage only. Backoffice and PR review remain pending.

## Issue #29 physical validation — 6 December 2026 (UTC)

The [NP-23 report](evidence/np-23/README.md) supersedes the pending validation
status in earlier records. The operator confirmed independent static review
and physical Raspberry Pi 5 validation at `4f0ff99` and `2c77a93` on
`feat/np-23-global-trail-condition`. The Pi suites passed 107/107 and 108/108,
respectively. Six original API responses document the core run. Final hardware
observations cover startup idle, on-demand feedback in both modes and the
five-second timeout. The LCD backlight limitation and the remaining unverified
physical cases are in the report.

Live GitHub shows #29 open, assigned to hugoArenaza-deusto, with no comments
and the Sprint 3 milestone. Project KevinSaurel/2 shows Todo, P0 and Sprint 3.
Formal blockers #9, #10 and #12 are closed and Done. GitHub lists #14, #15
and #21 as downstream dependencies. The [station guide](reference/storage-api.md#demonstration-workflow)
describes the operator and visitor workflows. NP-21 owns the backoffice
implementation. The next team step is PR review of the feature branch with
the physical evidence attached. Keep #29 open through review and merge.

## Issue #11 monitoring backoffice — current implementation (2 December, UTC)

Live REST reads verified issue #11 (`[NP-11] Implement station monitoring backoffice`)
open, assigned to `rubenalonsouria`, labelled P0 and `area:frontend`, with no
comments and the Sprint 2 milestone. Issue #10 is closed; related future issues
#16 and #18 are P1 Sprint 3 and #21 is P0 Sprint 3. These are issue metadata
observations, not Project custom-field observations.

The linked Project could not be read from this Windows session. GitHub CLI is not
installed or authenticated here, the public Project pages terminated their HTTPS
connections, and the unauthenticated REST issue endpoint does not expose Project
v2 item fields. Project owner/number, custom status, priority, dependencies and
board sprint remain unverified; no Project or issue state was changed.

The feature branch `feat/np-11-monitoring-backoffice` starts from `main` at
`f8f74c4`. The read-only Flask API now serves `monitoring.html` at `/`, with
dedicated monitoring CSS and JavaScript. The dashboard consumes the v1 status,
measurements and history contracts, requests `limit=100`, shows units, freshness,
LTCI reasons, timestamps and hardware/simulation mode, distinguishes stale,
missing, invalid, empty and network states, marks bad historical readings, and
keeps calibration separate. Weather, station analytics and multipoint areas are
prepared as explicit unavailable panels without implementing their future issues.
The new dashboard shell test is in `tests/test_monitoring_dashboard.py`.

`problems` reports no diagnostics for the changed files, `node --check` passes for
the dashboard JavaScript, the dashboard integration test passes on Windows, and
manual Flask smoke checks pass for the page, assets and empty history contract.
The complete existing suite cannot import on Windows because `fcntl` is absent;
the configured interpreter is Python 3.10 although the project declares Python
3.11+. A separate classification-suite attempt also showed unrelated baseline
fixture failures, so neither result is evidence against this dashboard change.
Physical sensor-to-dashboard evidence, stale-data timing on the station and PR
review remain pending. Before committing, re-read issue #11 and the Project
access limitation; after committing, append and amend the required agent-log
record before handing off.

## Issue #10 physical validation and PR handoff

Branch `feat/np-10-persistence-api` starts at merged #12 on main (`f1d8b89`).
GitHub and Project KevinSaurel/2 show #10 open, In Progress, P0, Sprint 2,
assigned to hugoArenaza-deusto, with no comments. Both formal blockers #8 and #9
are closed. It blocks #11, #15, #19 and #29. Project items #11 (P0 Sprint 2),
#15 (P1 Sprint 3) and #29 (P0 Sprint 3) are Todo. This supersedes older handoffs
that describe #9 or visitor feedback as pending integration.

The [station guide](reference/storage-api.md) describes the local collector, mode-bound
SQLite schema, v1 API, hybrid retention and Raspberry Pi acceptance procedure.
The user confirmed manual architectural review and an independent 92-test pass.
A follow-up corrected status freshness for unavailable results using two acquisition
intervals from the original sample time. The regression reproduced the original bug;
all 94 tests passed after the fix. The feature branch was published at `36b706d`.
On 2 December the operator reported 94 passing tests on the Pi 5 and verified
hardware acquisition, actuator feedback, all four local REST routes, persistence
across collector restart, acquisition during API downtime and status access from
a second LAN device. The [physical validation report](evidence/np-10/README.md)
records the operator's excerpts and observations. The physical database was
unavailable in the development checkout. The evidence documentation awaits
commit and inclusion in the PR. Keep #10 open through review and merge.

## Issue #9 classifier handoff (30 November, UTC)

Main was fast-forwarded to `5bbd8b1` (merged PR #27 containing #8). Issue #8
is closed. Live reads verified #9 open, assigned to hugoArenaza-deusto, without
comments, P0 and In Progress in the linked KevinSaurel Project 2, under Sprint
2 (17 November–3 December). Its recorded blocker #7 is closed. This supersedes
the earlier issue and Project snapshots below.

The local review branch `feat/np-09-trail-condition-index` implements the
owner-approved LTCI model in `naturepath.classification`. The owner approved
the independent audit findings. The corrections verify published calibrated
tilt against the axes and classify with the recomputed angle, validate
freshness declarations against trusted cadence,
and expose the earliest valid deadline. ADC bands are bound to the selected
profile hash, with an explicit indication for interpolation between bands.
The full suite passed 68 tests, including both directions of tolerance crossing
at 4°, 7° and 10°, equivalence against 24 approved scores and monotonicity
across 156 comparable pairs. Offline replay with the original #7
profile and #8 timestamps produced 36 unavailable results for soil ADC 0,
with valid water and inclination factors retained.

The operator confirmed the hardware preflight and a 30-second Pi capture with
the #7 profile produced six frames. All six returned unavailable because water
ADC was 3239–3256, above the calibrated ceiling of 3156. Soil was DAMP and
inclination LOW. The operator confirmed that the water sensor was dry and
approved experimental extrapolation above 3156 through 4095 for the #7 profile.
Offline replay of the same six frames with LTCI v1.1 gave score 1 (caution)
in every frame. The approved v1.2 mapping puts scores 0 and 1 in good. The
v1.2 replay gives score 1 (good) in all six frames and preserves the earlier
results. See the [original capture](evidence/np-09/README.md), [v1.2 results](evidence/np-09/replay-ltci-v1.2.md)
and [LTCI contract](reference/trail-condition-index.md).
Commit and PR review remain pending. #12 must enforce the earliest
observation deadline independently of the collector. The current receipt-based
timeout does not satisfy that contract. The user requested local changes for
review before any commit or publication. The owner-approved multi-station
extension remains future work.

## Issue #8 acquisition handoff (29 November, UTC)

The #7 status below is historical. GitHub closed #7 and Project KevinSaurel/2
marks it Done. PR #26 merged its evidence commit `e5bfb43` into main at
`ae41fa9`. No #7 source evidence was changed by #8.

Issue #8 is open and In Progress, P0, assigned to hugoArenaza-deusto in the
Sprint 2 milestone and Project sprint, without issue comments. GitHub lists
closed #6 as its formal blocker and #10, #12 and #17 as directly blocked by
#8. The #9 and #11 guides also consume the sample contract. #9–#11 are Todo
and #12 is In Progress. Kevin's open PR #24 was inspected at `b1c8a43`.
Its fast controller can share the collector's device and reentrant lock.
The integration and real button latency check remain with #12.

The local branch `feat/np-08-acquisition-loop` starts at `ae41fa9`.
[Acquisition](reference/acquisition.md) defines the CLI, JSON Lines v1, two-period age
limits, measurement timestamps and calibration reference behavior. The driver
preserves the original tilt and axes. The collector derives a second tilt
from the explicit #7 level vector. A host-wide flock and the old calibration
lock protect hardware construction through cleanup. Simulation is opt-in.

The first two three-minute hardware runs emitted telemetry but exited 1 on
SIGTERM. The Pi's Blinka PulseIn import replaced the CLI signal handler.
The DHT adapter now preserves it during lazy startup. The regression covers
a signal arriving on both successful and failed initialization. The operator
confirmed the sensors were free and authorized the read. All 42 automated
tests passed, including the original 27 workbench/evidence tests.

The corrected [three-minute Pi run](evidence/np-08/pi-run.jsonl) produced
36 hardware samples at the default five-second interval. All 36 soil, water,
accelerometer and button readings were fresh. Two DHT checksums failed, leaving
34 fresh ambient readings. All 36 samples carried the #7 level reference.
Soil A0 remained 0 and the button was unpressed throughout. No controlled
stimulus was applied. SIGTERM returned 0 with empty stderr. A separate
process then reacquired the lease and fuser showed no sensor device in use
within the operator account's visibility.

The operator confirmed the soil probe reads 0 ADC counts in air without soil
contact. Successful zero readings retain their original value and validity.
Issue #9 owns interpretation outside the calibrated ranges.

The user reported a satisfactory external review and approved commit and push
of the #8 branch. The user will open the PR manually. GitHub review and merge
remain pending.
Keep classification, storage/API, dashboard and visitor feedback in their
respective issues. Earlier handoff entries below describe previous snapshots.

## Issue #7 evidence revised after operator review

On 29 November, Codex analysed the 11 existing hardware captures (320 samples)
and the saved experimental profile without changing originals or accessing GPIO.
See [calibration results](evidence/np-07/calibration-results-2026-11-29.md), including the linked
CSV/JSON exports and profile handoff contract for #9. This supersedes the older
statements below that no real calibration references exist or soil response has
never been recorded. Those paragraphs describe the earlier sessions.

The user reported an external review and supplied operator clarifications: water
was completely dry/wet as labelled (the contradictory dry note was a data-entry
error); all moisture conditions used the same type of soil; 0° used a level
surface, 90° a right angle, and 10°/30°/45° were visually estimated without an
instrument. See the hash-bound operator supplement linked from the results report.
This explicitly resolves the previous dry-water uncertainty without changing notes
or measurements. Raw files and their original SHA-256 hashes remain unchanged.

Soil provisional raw boundaries remain 1496 and 2340.5; water decreases with wetness
and has boundary 1340.5. The references are sufficient as initial experimental
calibration for the MVP, not scientific validation or independent reproducibility.
All stored angles match default zero; final-zero recomputation differs from the
nominal 30° estimate by +4.781°, which cannot be treated as sensor accuracy error.
No independent repeats, fully specified soil placement or traceable ambient
reference exist. The team must decide whether the live known-angle/repeatability
criteria require additional physical work before closure; #7 remains open.

Live GitHub reads verified #7 open, P0, both KevinSaurel and hugoArenaza-deusto
assigned, Sprint 2 milestone (due 3 December), no comments, and #6 closed as its
dependency. Authenticated CLI reads now verify Project KevinSaurel/2,
`Nature Path-iotFinalProject`, Status `In Progress`, Priority `P0`, Sprint `Sprint 2`.
This corrects the older Project-access limitation below; no remote state changed.

Branch `feat/np-07-calibration-evidence` starts at main `db2b048`, preserving the
separate #12 branch. Twenty-seven tests passed (20 calibration + 7 evidence).
The exporter now derives condition counts/default-zero warnings dynamically;
session-specific statements are explicit optional context, bound to source hashes.
The operator reported a satisfactory external review and approved publication.
The PR asks the team to accept approximate angular references and the measurements
for initial MVP use, with independent reproducibility still unverified. It also
proposes assigning equality to the wetter category and keeping all thresholds
experimental. Final team approval is pending.

The user resumed preparation on 19 November, initially with modules disconnected;
a port map and local visual calibration tool are now implemented. See the
[19 November session record](sessions/2026-11-19.md) for this work. The previous
[session summary](sessions/2026-11-12.md) is historical, not a current stop request.

## Project and accepted scope

NaturePath is a University of Deusto IoT group project (2026–2027) by Hugo Arenaza,
Kevin Saurel and Ruben Alonso. It provides inclusive trail-condition guidance via
sensing, analysis and physical feedback. It is not a safety/accessibility guarantee.

The user confirmed: implement the complete MVP first and scale only if needed.
The supplied proposal assessment permits a local server and does not itself make
MQTT, cloud platforms or Edge AI mandatory. On 26 November the live GitHub issues
established the current team plan: Sprint 2 review on 3 December, final submission
by 11 December and a live demo during the week of 14 December. These dates come
from GitHub milestones/issues #13/#22, not an independently checked final brief.
Local MQTT is now a planned P1 Sprint 3 issue (#17), after the core vertical slice.
This explicitly corrects the previous unconfirmed-date and blanket MQTT-extension
assumptions; cloud platforms and trained models are still extensions.

Target: Raspberry Pi 5 + Grove sensors + Python + Flask + SQLite; LCD, LED, buzzer
and a visitor button. The experimental index uses `good`, `caution`, `poor` and
`unavailable`. Keep the primary visitor experience physical; the dashboard is for
monitoring. All required hardware is available according to the user. The reported
board labels/revisions are now recorded in `docs/hardware.md`; connections,
chip identification where inferred and calibration remain unverified. Later that
day, real readings and user-observed output checks were obtained as noted below.

## Repository and reference material

- Local repository: `/home/hugokevinruben/NaturePath`.
- GitHub: https://github.com/KevinSaurel/NaturePath; HTTPS remote, default branch `main`.
  Work on task branches; this workflow update uses `docs/github-project-workflow`.
- Account used for successful pushes: `hugoArenaza-deusto` (different from owner).
- Original proposal: `docs/challengeIoT_groupXX-1.pdf`; searchable text in `docs/challenge.md`.
- Lab archive: `~/IoT_labs_y_proyecto_contexto.zip`; Labs 1, 3, 4, 5, 6 and proposal.
  No separate Lab 2 handout is present. Nested repositories were not imported.
- Existing lab setup: `~/lab4`, `~/lab5`, `~/grove.py`, `~/grove_env`.
- Active plan: [roadmap.md](project/roadmap.md); the earlier backlog is retained as history.
- Required commit records: [agent-log.md](agent-log.md), following root `AGENTS.md`.

Do not upload the raw lab archive or a verbatim chat transcript. Teaching materials
and conversation may contain credentials; document only relevant project context.

## GitHub coordination (26 November 2026 snapshot)

The user requires checking the related issues and configured Project before
committing. This is now part of root `AGENTS.md`; see the operational commands in
[git-setup.md](guides/git-setup.md#current-issue-and-project-workflow). Recheck live data
before each task/commit rather than treating this snapshot as authoritative.

- All 22 issues were retrieved via the GitHub connector. Issues #1–#6 are closed;
  #7 (real calibration) and #8 (acquisition) are open with issue status
  `In progress`; #9–#22 are open with issue status `Todo`. Project custom field
  values and Project URL/owner/number remain unverified until Project access works.
- Official milestone dates: Sprint 1, 3–17 November; Sprint 2, 17 November–3 December;
  Sprint 3, 3–11 December. The four local roadmap stages are implementation
  increments, not official sprints. Issue #13 requires a real sensor → storage →
  visualisation review; #22 covers final release/ALUD submission and the live demo.
- The deletion commit `5558231` supports #7 (Kevin and Hugo assigned), and extends
  the workbench originally tracked by closed #4. It does not complete #7, whose
  criteria still require real labelled captures, repeatability and exported profiles.
  This follow-up documents that relationship without rewriting earlier commits.
- Issue #6 is marked Done in GitHub, while local physical evidence still lacks
  soil wet/dry response and a button press transition. Preserve that distinction;
  task state alone does not validate hardware. No remote issue was changed.
- `gh` 2.46.0 was installed from Debian's arm64 package at `~/.local/bin/gh`.
  System installation required an unavailable sudo password, so the approved
  user-local installation was used. No CLI login or GitHub environment credential
  existed at the check. The user was asked to authenticate interactively with
  Project read access; do not ask for or print tokens. Connector login is separate.
- GitHub `main` was read at `f890da4` during this check; local `ec4679a` and
  `5558231` were not present there. Do not assume they were pushed. No push,
  PR, review, issue transition or Project edit was performed by this update.

## Verified state

- Pi 5 Model B Rev 1.0, aarch64, Python 3.13.5.
- `~/grove_env` contains the Grove setup and Flask 3.1.3.
- `~/grove_env/bin/python ~/lab4/check_setup.py` passed on 12 November 2026:
  Pi 5 GPIO backend available, HAT ADC responds at `0x08`, installed Grove default matches.
- The project environment diagnostic runs with system Python and `grove_env`.
- Calibration software: 13 unit/integration tests pass without hardware. System
  Chromium/Playwright completed simulated start/stop, two water captures, reference
  calculation, simulated output and desktop/mobile checks without JavaScript errors.
  These results establish software behaviour, not real sensor compatibility.
- Open-Meteo returned HTTP 200 from the Pi without an API key for Bilbao weather
  and hourly precipitation/probability fields. It is the Lab 5 provider.
- Initial repository, English README and roadmap were pushed and verified against
  `origin/main`. Later agents must recheck live Git state rather than assume it.

The local calibration tool is now implemented in `naturepath.calibration`, with
lazy hardware adapters, raw readings, labelled batches, partial/reference profiles,
CSV/JSON exports and bounded actuator tests. The isolated project `.venv` contains
Flask, smbus2 and the optional Adafruit DHT driver; the lab venv was not modified.
Use `bash scripts/run_calibration.sh` and the Pi browser at `http://127.0.0.1:5050`.
It starts disarmed until the page's start action. `--simulate` is explicit and
stores data separately. See [calibration.md](guides/calibration.md).

On 19 November the user connected the modules and authorised manual API checks.
I2C scanning detected `0x08`, `0x3E` and `0x4C`. Real accelerometer, ambient and water
channel readings arrived. Soil A0 stayed at raw 0 / 0 mV; wet/dry response is still
unverified. The user confirmed LCD text, buzzer, button LED and LED bar physically.
The button input was read as unpressed but a press transition was not observed.
Ambient readings arrived with intermittent DHT failures. No real calibration
references or complete profiles were produced.

The initial acquisition hang and HTTP 400 on stop were traced to Blinka's interactive
optional-dependency prompt during the DHT import. The driver now sets
`BLINKA_SKIP_DEPENDENCY_CHECK=1` internally before that import; no user `.env` is
required. Stop responds 200 when complete or 202 while a read is finishing, with
an explicit frontend stopping state. Fifteen tests passed on 19 November, including
two regressions; real browser start/stop/restart also passed. These corrections
were left uncommitted at the interruption and documented/committed on 24 November.

On 26 November the user requested deletion of saved calibration records. Each
capture now has a **Borrar** action with confirmation, available after acquisition
fully stops. The token-protected API removes the selected capture from disk,
state and future exports in its own mode. If the saved profile uses that capture,
the whole profile is removed and must be rebuilt explicitly; unrelated captures
and profiles are preserved. Existing downloaded exports are unchanged. Twenty
automated tests pass, including deletion, restart, exports, profile invalidation,
mode isolation, running/stopping guards and file-error handling. A Chromium check
with temporary simulated data passed capture, disabled deletion while running,
cancel/confirm, final-row removal, profile/status clearing, export, reload and mobile
width checks without JavaScript errors. No physical hardware activity was performed
for this change.

The user explicitly stopped testing on 19 November. Acquisition was confirmed
stopped then, with the page still served. Do not resume physical tests until the
user requests it. No hardware activity was performed for the 24 November question.
The monitoring/history API, weather integration and systemd MVP services remain
pending. The calibration API is not the final MVP API.

## Decisions to preserve

- Start with Open-Meteo for the academic MVP: no weather account/token is needed.
  The proposal mentions Euskalmet as a possible later source; OpenWeather and
  WeatherAPI are different services. Credit Open-Meteo when displaying its data.
- Use the confirmed LED bar v2.1 as the main visual indicator; the Red LED Button
  v1.0 supplies the visitor button and an acknowledgement LED. Both need two
  digital signals; check the complete HAT pin map before assigning ports.
- Manufacturer family docs suggest DHT11 for the ambient sensor and MMA7660FC
  for the ±1.5g accelerometer; these are expected identities, not physical chip tests.
- Do not hard-code example GPIO assignments from the labs.
- Calibrate thresholds using actual observations. ADC voltage percentage is not
  calibrated soil water content; CPU temperature is not ambient temperature.
- Keep acquisition, classification, outputs, storage and HTTP separate. One process
  owns GPIO; HTTP requests/reloaders must not start additional acquisition loops.
- A failed mandatory sensor must not yield `good`; loss of optional weather context
  should be exposed without disabling valid local feedback.
- Local MQTT is P1 Sprint 3 work in GitHub #17, after the core flow. Cloud
  platforms, trained anomaly detection and distributed outdoor nodes remain extensions.

## Pending inputs and next implementation step

The user later confirmed all modules were connected. Assigned map: moisture A0, water
A2, expected DHT11 D5, buzzer D16, LED bar D22 (data 22/clock 23), red LED button
D24 (LED 24/input 25), LCD and accelerometer on separate shared-bus I2C sockets.
Initial wiring and tests are recorded above. Any later rewiring requires power off.

When the user resumes tests: verify soil response and button input, then collect soil
references (dry/damp/wet), water references (dry/wet), and an immobile level vector
plus known-angle checks. Confirm ambient chip identity and timing reliability.
The tool rejects overlapping reference ranges and keeps captures/errors explicit.
Confirm the monitored location and remaining submission details; use the official
GitHub milestone dates above for scheduling. Real physical evidence is required
before treating a profile as validated. Acquisition #8 can proceed independently
of soil samples, as the current #7/#8 implementation guides explicitly state.

## Operational history and limitations

Early sessions were isolated: DNS, system devices and sudo were restricted. Full
access later exposed real hardware and network access; these initial restrictions
are historical, not current evidence that I2C or networking is broken.
The GitHub connector previously rejected writes with 403; HTTPS Git pushes worked.
Access policies and credentials may change; verify them when needed.

GitHub credentials were disclosed in the conversation. They must never be copied
into this repository. The user was advised to revoke them; revocation is unverified.
Authentication was supplied transiently without adding credentials to Git config.

Keyboard setup is a separate unresolved support issue: `raspi-config` applied
Spanish (`es`) to system and labwc configuration and keyboard-setup was active,
but the user reported that the keyboard still behaved incorrectly. Do not claim
that issue is resolved; physical keyboard versus VNC/SSH access was not clarified.
