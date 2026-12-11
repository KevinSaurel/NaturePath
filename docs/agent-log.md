# Agent activity log

Read [current context](agent-context.md) first for the latest state. Follow
[AGENTS.md](../AGENTS.md) when adding records. Entries describe work and evidence,
not a verbatim conversation. Never include credentials.

The first four entries below were reconstructed on 12 November 2026 from Git
history and the current agent's conversation/tool results. They are retrospective,
not contemporaneous records written by earlier agents. Exact times are not inferred.

## 2026-11-12 UTC — Codex — initial project preparation (retrospective)

**Commit:** `d920474` — `chore: prepare NaturePath IoT project from challenge document`

**What:** Created the repository scaffold, copied the proposal PDF, extracted its
text, and added requirements, architecture, backlog, hardware/Git notes,
`requirements.txt`, a starter package and `scripts/check_environment.py`.

**Why:** The user asked to inspect the challenge and prepare the existing empty
GitHub repository before starting implementation. The proposal established the
moisture-first MVP, local feedback, HTTP, SQLite and dashboard requirements.

**Validation:** Ran the diagnostic with system Python and the existing Grove venv;
compiled the Python scaffold and checked whitespace. Initial Git access attempts
failed in an isolated session. Later HTTPS publication succeeded after access changed.

**Limitations / next:** This was scaffolding, not a working MVP. Physical sensors,
actuators, calibration and application features remained unimplemented.

## 2026-11-12 UTC — Codex — HTTPS authentication documentation (retrospective)

**Commit:** `c663514` — `docs: document HTTPS authentication for project repository`

**What:** Updated `docs/git-setup.md` for HTTPS and the actual authenticating account,
`hugoArenaza-deusto`, while retaining the original access errors as historical context.

**Why:** The repository owner is `KevinSaurel`, but authentication must use the
account associated with the credential. The user requested publication from the Pi.

**Validation:** An initial authentication attempt was rejected. A subsequent
user-provided credential successfully pushed `main`; local and remote SHA were
both `c663514c2094f310c4b482c18309c6761798f70e`.

**Limitations / next:** Credentials were used transiently, not embedded in the
remote URL or project files. The user was advised to revoke disclosed credentials;
revocation was not verified. Application development remained pending.

## 2026-11-12 UTC — Codex — English README (retrospective)

**Commit:** `30aaac9` — `docs: translate project README into English`

**What:** Translated the README, shell-example comments and workflow examples
into English, preserving the stated project scope and pending implementation status.

**Why:** The user explicitly requested an English README.

**Validation:** Checked whitespace and successfully pushed the commit to `main`.
No application tests were needed for this translation.

**Limitations / next:** Existing Spanish documentation was retained. The change
did not implement or validate any sensor or server functionality.

## 2026-11-12 UTC — Codex — lab-aligned MVP roadmap (retrospective)

**Commit:** `1589eb8` — `docs: plan MVP implementation aligned with IoT labs and rubric`

**What:** Added `docs/roadmap.md`, linked it from the README and original backlog,
and updated hardware observations with the successful real-host diagnostic.
Reviewed the lab archive's handouts and code examples and the assessment text
supplied by the user. Kept teaching archives and nested repositories out of Git.

**Why:** The user confirmed hardware availability and asked for implementation
order and their own preparatory tasks. The later scope clarification was to finish
the MVP before scaling. The supplied proposal rubric permits a local server and
does not make cloud/MQTT/Edge AI mandatory for that MVP.

**Decisions:** Plan four demonstrable increments: sensing/minimal API; analysis
and physical feedback; SQLite/weather/dashboard; autonomous operation and validation.
Start with the Lab 5 Open-Meteo provider, without an API key. Keep Euskalmet,
MQTT/platforms, learned health detection and distributed nodes as later options.
Do not guess sensor models, GPIO wiring or classification thresholds.

**Validation:** Existing Lab 4 checker passed: Pi 5 GPIO backend, HAT at `0x08`,
matching installed Grove ADC default. A real Open-Meteo request returned HTTP 200
without a key and included requested current/hourly fields. Checked local Markdown
links and whitespace. Push succeeded; local and remote SHA both matched
`1589eb81179f4e16502c935e1eaba0f5cac4c0f5`.

**Limitations / next:** Passing the setup checker does not test individual modules.
Obtain exact models/port mapping and collect physical calibration observations.
The final implementation deadline remains unconfirmed. No application features
were added by this planning commit.

## 2026-11-12 UTC — Codex — agent handoff and required commit records

**Commit subject:** `docs: establish agent handoff context and commit logging rules`

**What:** Added root `AGENTS.md`, `docs/agent-context.md` and this activity log;
linked them from the README. Reconstructed prior commit records and summarised
accepted scope, verified environment, source locations, unresolved issues and next inputs.

**Why:** The user asked to preserve agent context from this conversation and to
require every agent to explain its work after every commit. `AGENTS.md` uses the
standard uppercase filename so coding agents can discover the instructions.

**Workflow decision:** Write the record immediately after a work commit, then amend
only that agent's just-created unpublished commit to include it before pushing.
Use the commit subject for self-identification to avoid recursive SHA changes.
Logging-only amendments do not generate another record. Published/shared history
must not be amended. Keep the current handoff context separate from historical entries.

**Validation:** Checked local documentation links, whitespace and absence of
GitHub token strings in the new/updated documentation. This documentation-only
change does not require application tests. Remote publication is checked after
push; consult live Git refs for publication state rather than treating this record
as proof of a future push.

**Limitations / next:** The user is still preparing hardware information before
coding. Exact models, wiring, location and calibration observations are outstanding.
Keyboard behaviour remains unresolved despite configuration changes. Credential
revocation is unverified. Continue with Sprint 1 only within the user's authorised scope.

## 2026-11-12 UTC — Codex — confirmed module inventory and LED bar plan

**Commit subject:** `docs: record Grove module inventory and LED bar design`

**What:** Replaced the generic hardware checklist with all eight user-reported
module names/revisions in `docs/hardware.md`. Added expected interfaces, candidate
local drivers, pending connection fields, validation order and manufacturer links.
Updated the current handoff and roadmap to use LED Bar v2.1 as the main visual
indicator and Red LED Button v1.0 as the visitor input/acknowledgement device.

**Why:** The user supplied the actual inventory and selected the LED bar to model
a future park entrance. Recording the two-signal requirements prevents future
agents from treating the bar or LED button as a one-GPIO plain LED/button.

**Decisions / assumptions:** Reported board markings are user-confirmed; DHT11 and
MMA7660FC identities and LCD/accelerometer addresses are expected from manufacturer
family documentation and remain physically unverified. The LED bar uses explicit
status masks, with LCD explanations, rather than an unexplained precision scale.
No GPIO assignments or calibration thresholds were invented.

**Validation:** Consulted Seeed manufacturer documentation for the LCD, ambient
sensor, accelerometer, LED bar, LED button and water sensor. Inspected existing
Grove source for JHD1802, LED button, water, moisture and ADC; observed contradictory
wet/dry example thresholds in the water module, so calibration is required.
Checked local documentation links, credential patterns and Git whitespace.
Documentation-only change; no hardware activation, library installation or
application tests performed. Verify publication through Git refs after pushing.

**Limitations / next:** Obtain the current module-to-port mapping or agree a new
conflict-free layout; confirm inferred device identities and electrical compatibility,
then run bounded individual hardware tests and physical calibration. The full
MVP implementation remains pending.

## 2026-11-12 UTC — Codex — session close-out

**Commit subject:** `docs: close agent session for 12 November 2026`

**What:** Added `docs/sessions/2026-11-12.md` summarising the day's work, decisions,
reported inventory, verification evidence, unresolved items and ordered resumption
steps. Updated `docs/agent-context.md` to mark the session closed at the user's
request and link the summary.

**Why:** The user asked to publish a final daily agent record and continue another
day. A concise handoff avoids redoing preparation or mistaking planning for working
hardware/software. No further implementation or hardware activity is to continue
as part of this session.

**Validation:** Confirmed the repository was clean and synchronised before the
close-out change. Checked local links, credential patterns and Git whitespace.
No application tests were run for this documentation-only change. Publication and
clean working-tree state are checked after push, without claiming them in advance.

**Limitations / next:** MVP implementation, individual module tests and calibration
remain pending. Next session starts with current connections or an agreed port map,
especially the two-signal LED bar and LED button. Preserve the known uncertainties
about driver identities, keyboard behaviour, credential revocation, location and deadline.

## 2026-11-19 UTC — Codex — visual hardware calibration workbench

**Commit subject:** `feat: add local visual Grove calibration workbench`

**What:** Added the local Flask calibration app, lazy real/simulated hardware
adapters, Spanish HTML/CSS/JS interface, source packaging, isolated project venv,
launcher, 13 automated tests and a physical calibration guide. Assigned moisture
A0, water A2, expected DHT11 D5, buzzer D16, LED bar D22 (22/23), red LED button
D24 (24/25), LCD and accelerometer to shared-bus I2C connectors. Updated the README,
hardware/context/roadmap, test notes and 19 November session record.

**Why:** The user confirmed all modules were disconnected and requested a port
assignment and visual calibration programs. The tool turns stable real observations
into reviewable references instead of guessing thresholds from lab examples.

**Decisions / assumptions:** Physical wiring and exact chip identities remain
unverified. Start the page disarmed and require explicit acquisition/output actions.
Use one acquisition worker, independent per-sensor errors, bounded output tests,
GPIO/I2C cleanup and a process lock for this tool. Simulation is explicit, visibly
labelled, stored separately and never a fallback. Derive cutoffs only from separate
observed ranges, keep partial profiles explicit, and use an immobile mean gravity
vector for zero; known-angle captures are validation evidence, not a fitted scale.
DHT polling is spaced by at least three seconds, even after failure.

**Validation:** 13 unittest checks passed, including overlap/polarity, moving-zero
rejection, cleanup after DHT failure, capture failure/cancellation, persistence,
mode isolation, cached observation counting and HTTP input/command guards.
Python compilation, launcher syntax, Markdown links, whitespace and token-pattern
checks passed. Built a wheel and verified the HTML/CSS/JS are included. System
Chromium/Playwright completed two simulated water captures, reference calculation,
a simulated output action and stop; no JavaScript errors or mobile overflow.
A final UI check confirmed Spanish profile messages. The real-mode launcher served
HTTP 200 with acquisition disarmed and no readings. Preview processes were stopped.
The isolated install reported an unrelated inherited types-flask-migrate dependency
warning; required imports and application checks passed. The shared lab venv was
not modified. The server restarted during development; saved state was checked
before resuming rather than repeating the completed install.

**Limitations / next:** No physical sensor read, GPIO activation, wiring change or
real calibration was performed by this task. The user must connect with power off,
confirm the map and observe individual tests. Start with dry/damp/wet soil and
dry/wet water batches, then level/known-angle checks; verify real DHT11 reliability
and output mapping. The final trail classifier, monitoring API/dashboard, weather
and autonomous MVP services are still pending. This app remains a local calibration
server, not a cloud-hosted Site or production deployment. Check Git refs after push
for publication state; do not infer publication from this pre-push record.

## 2026-11-26 UTC — Codex — delete saved calibration captures

**Commit subject:** `feat: allow deleting saved calibration captures`

**What:** Added a token-protected per-capture deletion endpoint and Spanish
**Borrar** buttons with confirmation in `src/naturepath/calibration.py`,
`static/calibration.js`, `static/calibration.css` and
`templates/calibration.html`. Updated `tests/test_calibration.py`,
`docs/calibration.md` and `docs/agent-context.md`.

**Why / decisions:** The user requested removal of saved calibration records.
Deletion requires acquisition to be fully stopped, removes only the selected
capture in the current mode, updates future exports and clears a deleted capture's
status. If the saved profile references that capture, remove the whole profile
before deleting the observations to prevent stale references after restart;
rebuilding remains explicit. Unused-capture deletion preserves the saved profile.
Other captures and already-downloaded exports remain intact. File failures return
JSON errors and retain the record when its file cannot be removed; a profile
already removed before a subsequent file failure must be rebuilt after retrying.

**Validation:** All 20 unittest checks passed after the final code/test edits,
including five new deletion regressions covering page-token protection,
unknown/repeated IDs, disk/restart persistence, CSV/JSON exports, hardware/simulation
isolation, running/stopping guards, dependent/unused profiles, level reset and file
permission errors. A temporary simulated Flask server and system Chromium via
Playwright passed capture, disabled deletion while running, cancelling and accepting
the confirmation, final-row removal, profile/status clearing, empty JSON export,
reload/reinitialisation persistence and a 390px viewport overflow check, with no
JavaScript errors. The sandbox initially blocked the local server socket; the same
browser check passed with approved escalation. `git diff --check` passed.
No physical sensors or actuators were activated, and no existing calibration data
was deleted by validation.

**Limitations / next:** Deletion is permanent and applies to whole captures, not
individual samples. Export first if a backup is needed. Restart an existing
calibration server and reload its page to use the updated code. Real soil/button
verification, physical reference collection and remaining MVP work are still
pending; no hardware validation is claimed. This commit is local; no push was
requested or performed.

## 2026-11-26 UTC — Codex — GitHub issue and Project coordination

**Commit subject:** `docs: align agent workflow with GitHub issues and milestones`

**Issue references:** `Refs #5, #7`. This is a follow-up to closed tracking issue
#5, and documents that capture deletion in `5558231` supports still-open #7.
Neither reference claims completion of outstanding physical calibration.

**What:** Added live issue/Project checks before work and each logical commit to
`AGENTS.md`, including acceptance criteria, comments, status, priority,
dependencies, assignees and official sprint. Documented task branches, issue
references, evidence/PR review requirements and access-limit reporting in
`docs/git-setup.md`. Reconciled `docs/agent-context.md` and `docs/roadmap.md` with
GitHub's three official milestones, 3 December review, 11 December submission,
week-of-14-December demo and P1 local MQTT task #17. Renamed the old roadmap's four
stages as implementation increments rather than official sprints. Preserved
historical records and distinguished issue status from unread Project fields.

**Why / decisions:** The user requested alignment with configured GitHub tracking
and installation of gh if necessary. Retrieved all 22 issues via the connector,
reviewed the related issues/acceptance guides, and rechecked #5/#7 and #7 comments
before committing. Issues #7/#8 remain In progress, #1–#6 are closed, and #9–#22
are Todo in the issue metadata snapshot. Issue #6's Done state is not additional
physical evidence for local soil/button uncertainties. Do not close #7 based on
software-only work. Created local branch `docs/github-project-workflow`; earlier
commits were not rewritten. No issue, Project item, assignment or milestone was
changed remotely, and no comment/message was posted.

**CLI setup / access:** gh was absent. The approved system apt installation could
not proceed because sudo required an unavailable interactive password. Downloaded
Debian's gh 2.46.0-3 arm64 package and installed its executable with approved
user-local access at `~/.local/bin/gh`, without changing system packages. The
executable is on PATH and reports version 2.46.0. CLI auth status reports no login;
no existing CLI auth configuration or GitHub environment credential was detected.
The user was asked to authenticate interactively with read:project access. The
GitHub connector supplies issue reads but no Project v2 read operation, and public
web reads of the repository/user Project pages failed. Project URL/owner/number,
custom fields and item status therefore remain unverified; no values were inferred.

**Validation:** `gh --version`, command discovery and issue-view help succeeded;
`gh auth status` correctly reported missing authentication. Connector reads
verified all issue metadata, related criteria/comments, milestone dates, no open
PRs and remote main at `f890da4` during this check. Local commits `ec4679a` and
`5558231` were not on that remote main snapshot. Checked local Markdown file links,
reviewed the documentation diff and ran `git diff --check`, all successfully.
The documented authenticated CLI/Project commands could not be exercised before
login. Application tests were not rerun for this documentation/setup change; no
application code or hardware was touched.

**Limitations / next:** Complete interactive gh login, then identify and read the
actual linked Project, fields and related items; record verified ownership/status
and any mismatches. Check live refs again before publishing, then use the team's
PR review flow with issue references. This documentation commit is local; no
push, PR creation, review or merge was requested or performed.

## 2026-11-29 UTC — Codex — Issue #7 hardware calibration evidence

**Commit subject:** `feat(calibration): export real hardware references for the MVP` (Refs #7).

Archived 11 hardware captures (320 observations), CSV readings, the original
profile, operator clarifications and a SHA-256 manifest in `docs/evidence/np-07/`.
The offline exporter and its regression tests reproduce the profile and distinguish
stored angles from angles recalculated with the saved zero. The results report
and agent context describe the substrate, corrected dry-water note and angle setups.

The operator reported a satisfactory external review and authorized publication.
Four proposals await final PR approval: use approximate angles as initial MVP
references, accept the measured batches without asserting independent reproducibility,
assign exact threshold ties to the wetter category, and keep the thresholds
experimental. Soil boundaries are 1496 and 2340.5 raw counts. Water has opposite
polarity and a 1340.5 boundary. Each condition has one batch. The intermediate
angles were estimated visually and reference uncertainty is unknown.

Verified the live issue, comments and Project fields before committing. Issue #7
was open, P0, Sprint 2 and In Progress, assigned to KevinSaurel and
hugoArenaza-deusto, with dependency #6 closed. The local author identity was
Hugo Arenaza <hugo.arenaza@opendeusto.es>. Regeneration from the original files
with operator context succeeded. All 27 tests passed (20 workbench and seven
evidence tests). Both working-tree and staged diff whitespace checks passed.
CSV uses LF line endings. No new hardware measurements were taken.

Next action at the time of this entry: publish the feature branch and submit
the evidence for team PR review. Final approval and issue closure remain pending.

## 2026-11-29 UTC — Codex — Issue #8 periodic acquisition

**Commit subject:** `feat(acquisition): implement periodic sampling and the v1 sample contract` (Refs #8).

Added the terminal collector, cross-process hardware lease and v1 sample contract
in `acquisition.py`, `ownership.py` and `sample.py`. Updated the hardware adapter
and calibration workbench to preserve observation times, coordinate GPIO/I2C and
restore the collector's SIGTERM handler across lazy DHT initialization. Documented
downstream integration, examples and the real run in `docs/acquisition.md`,
`docs/examples/acquisition-v1.json` and `docs/evidence/np-08/pi-run.jsonl`.
Updated architecture, handoff context and regression tests.

The five-second monotonic schedule skips missed ticks. Sensor records expose
freshness and errors independently. The optional #7 level reference supplies
a second tilt while preserving the original measurements. The operator reports
0 ADC in air without soil contact. Acquisition accepts successful zeros.
Interpreting values outside calibrated ranges remains with #9.

All 42 tests passed, including the original 27 calibration/evidence tests.
Working-tree and staged diff whitespace checks passed. The original #7 evidence
has no diff and the #8 run SHA-256 matches the externally reviewed artifact.
The earlier authorized 180-second Pi run produced 36 hardware samples, including
two DHT checksum errors isolated to that sensor. SIGTERM exited 0 and the lease
was reacquired. No new hardware run was performed for publication.

Rechecked issue #8 and Project 2: open, In Progress, P0, Sprint 2, assigned to
hugoArenaza-deusto, no comments, blocker #6 closed. Verified commit author
Hugo Arenaza <hugo.arenaza@opendeusto.es>. The user reported satisfactory
external review and authorized branch publication. The user will open the PR
manually. GitHub PR review and merge are pending. Button transitions and
controlled soil stimuli were outside the recorded run.

## 2026-12-02 UTC — Codex — Issue #10 persistence and REST API

Commit subject: `feat(storage): persist station cycles and expose the v1 REST API (Refs #10)`

The collector uses the acquisition loop and local visitor feedback controller.
Each cycle writes the sample, sensor records and LTCI result in one SQLite WAL
transaction. The shared sample/classification key supports future #29 references.
Age and count limits prune ordinary samples. Separate mode-bound databases
preserve provenance. The independent read-only API uses the LTCI validity
deadline for valid results and two acquisition intervals for unavailable results.
Expired results retain their original metadata in last_known.

Changes are in acquisition.py, collector.py, storage.py, api.py, the synthetic
simulation profile, test_storage_api.py and test_station_processes.py. The README,
architecture, station guide and handoff cover configuration, contracts and Pi checks.
The user reported manual architectural review and an independent 92-test run
before the freshness correction. The full 94-test suite passed again before
publication, including the two new freshness regressions and loopback process
restart coverage. The staged diff passed the Git whitespace check.

Issue #10 was open, assigned to hugoArenaza-deusto, P0 and In Progress in
Project 2, Sprint 2, with no comments. Blockers #8 and #9 were closed. The user
authorized feature branch publication. Real persistence and restart evidence,
LAN access from a second device and PR review remain pending. The station guide
includes the physical acceptance procedure.

## 2026-12-02 UTC — Codex — Issue #11 station monitoring backoffice

Commit subject: `feat(dashboard): implement station monitoring backoffice (Refs #11)`

Implemented the read-only station monitoring dashboard on feature branch
`feat/np-11-monitoring-backoffice`, based on `main` at `f8f74c4`. Added the `/`
dashboard route in `src/naturepath/api.py`, the operator page in
`src/naturepath/templates/monitoring.html`, dedicated assets in
`src/naturepath/static/monitoring.css` and `src/naturepath/static/monitoring.js`,
and the shell/asset regression in `tests/test_monitoring_dashboard.py`.
The dashboard consumes the released v1 status, measurements and history routes,
requests a 100-cycle history, renders units/freshness/classification reasons,
labels hardware versus simulation, preserves last-known classifications after
expiry, marks missing or invalid history readings, handles empty/unavailable/
network states and recovery, and keeps calibration separate. Future weather,
health/analytics and multipoint areas are explicit unavailable placeholders.
Updated `docs/agent-context.md` with the current issue handoff and Project access
limitation.

This was needed to complete the #11 operator-facing vertical slice over the
released #10 JSON contract. The design keeps the monitoring app read-only and
shares only the versioned API boundary; it does not implement the linked future
issues or embed the calibration workbench. The commit uses the local Git identity
configured for `rubenalonsouria`.

Checks actually run: changed-file diagnostics reported no errors; `node --check`
passed for the dashboard JavaScript; the focused Windows test
`python -m unittest discover -s tests -p test_monitoring_dashboard.py -v` passed
1 test; Flask smoke checks returned the page and both assets, and returned 200
with an empty list for `/api/v1/history?limit=100`; browser validation with
simulated API responses confirmed current readings, units, freshness, invalid
history markers, expired last-known classification, offline handling and
recovery to API online. `git diff --cached --check` passed.

The complete existing suite was not verified on this Windows environment because
its collector imports Linux-only `fcntl`; the configured interpreter is Python
3.10 while the project declares Python 3.11+. A separate classification-suite
attempt also exposed unrelated baseline fixture failures. No hardware run was
performed, so real sensor-to-dashboard evidence, screenshots from the station,
PR review and issue closure remain pending. The linked Project could not be read:
`gh` is unavailable/unauthenticated and both public Project page requests ended
unexpectedly; Project custom fields remain unverified. Next action is to run the
collector and API on the Raspberry Pi, attach real evidence, then publish the
feature branch and request review after rechecking the live issue and Project.

## 2026-12-06 UTC — Codex — Issue #29 recorded trail condition

Commit subject: `feat(trail): add recorded five-point trail condition and demo feedback (Refs #29)`

The single-station demo in `src/naturepath/trail.py` associates five illustrative
route points with explicitly selected sample IDs. The backend computes coverage,
the worst known score and the first relevant distances from those saved results.
The storage migration and API changes in `storage.py` and `api.py` preserve
NP-10 history, use the original LTCI deadline at save time and update references
and retention flags in one transaction. Coordinates and distances are illustrative.
Original samples retain the physical node identity and calibration provenance.

The collector, acquisition loop, feedback controller and two launch scripts
select live or recorded feedback independently of acquisition mode. SQLite reads
for demo feedback run outside the hardware lock. The station guide documents
the NP-21 contract and the Raspberry Pi procedure. The index guide, README and
agent context describe the implementation and handoff.

Before implementation, all 95 existing tests passed. Before publication,
`.venv/bin/python -m unittest discover -s tests` passed all 104 tests, including
the new trail tests and updated schema assertion. A separate simulated HTTP run
captured five distinct cycles, restarted the collector and API, replaced a
capture and reset while preserving history. Both launchers passed Bash syntax
checks. The staged diff passed whitespace checks. Its file list and additions
were checked for credentials, databases and generated artifacts.

At the pre-commit check, #29 was open, assigned to hugoArenaza-deusto, with no
comments. Project KevinSaurel/2 listed Todo, P0 and Sprint 3. Formal blockers
#9, #10 and #12 were closed. The owner authorized feature-branch publication
for independent code review and physical validation. Both remain pending.
Use the five-point procedure in `docs/storage-api.md` to record sequential
Pi captures, recapture, reset and LCD, LED and buzzer observations.

## 2026-12-06 UTC — Codex — NP-23 independent point captures

Commit subject: `fix(trail): require distinct samples and record capture confirmation (Refs #29)`

Independent review of `c8d3baa` found that a single cycle could fill all five
points. In `src/naturepath/storage.py` and `trail.py`, v3 adds a unique sample
index and checks ownership in the capture transaction. A different point
receives HTTP 409 with `sample_already_assigned`. Each new association records
its UTC confirmation time. Fresh retries preserve a known time. The global
summary now identifies its recorded context. The station guide documents the
contracts, retries and migration. Agent context records the review handoff.

V2 had no operator timestamp or evidence to select a location for a shared
measurement. The migration keeps unambiguous captures with a null confirmation
time, clears ambiguous associations, restores prior pins and preserves raw cycles.
The pre-migration read path applies the same coverage rule.

The full suite passed 104/104 on the reviewed base (2.930 s) and 107/107 after
the correction (2.899 s). The 12 trail tests passed (0.304 s). Twenty further
runs of the synchronized five-point contention test each yielded one success
and four conflicts. The tests in `tests/test_trail.py` and
`tests/test_storage_api.py` cover uniqueness, timestamps, retention, v1/v2
migration, rollback and compatible reads. The staged diff passed whitespace checks.

At commit time #29 was open with no comments, assigned to hugoArenaza-deusto,
P0, Todo and Sprint 3 in Project KevinSaurel/2. Its formal blockers #9, #10
and #12 were closed. Physical validation and independent verification of this
correction remain pending. Follow the five-point procedure in `docs/storage-api.md`.

## 2026-12-06 UTC — Codex — NP-23 on-demand visitor feedback

Commit subject: `feat(feedback): activate visitor outputs on button press (Refs #29)`

The operator requested a quiet station between visitor consultations.
The feedback controller gates the LCD and bar with the existing monotonic
display timer and debounced button. Acquisition supplies the configured duration
(default five seconds). The live and demo launchers expose the setting. The
hardware adapter blanks both rows at shutdown and invalidates its LCD cache
before writing. The hardware and station guides document operation and Pi checks.

The original 107 tests passed before implementation. At publication preparation,
the full suite passed 108/108 in 2.490 seconds. Feedback, integration, storage
and trail tests cover idle outputs, consultation timing, repeated presses,
source selection, LCD repaint and shutdown. Bash syntax checks for both
launchers and staged whitespace checks passed.

The operator reported physical validation of the previous NP-23 implementation.
Physical validation of this change remains pending. Check the actual idle LCD
backlight, consultation duration, reset and shutdown on the Pi. The monochrome
driver provides no backlight switching. Resetting an already empty demo does
not change its polled summary, so an active consultation expires on its timer.

GitHub issue #29 was open with no comments, assigned to hugoArenaza-deusto,
Todo, P0 and Sprint 3 in Project KevinSaurel/2. Dependencies #9, #10 and #12
were closed. The owner authorized feature-branch publication for validation.

## 2026-12-06 UTC — Codex — NP-23 physical validation evidence

Commit subject: `docs(trail): record final Raspberry Pi validation (Refs #29)`

Archived six original API responses in `docs/evidence/np-23/` and added a
report that separates those snapshots from operator-confirmed results. Updated
`README.md`, `docs/storage-api.md`, `docs/hardware.md` and
`docs/agent-context.md` to explain the operator and visitor workflows and
supersede the pending physical checks recorded above. The NP-21 backoffice is
separate work. This commit contains documentation and evidence only.

The operator confirmed independent static review and physical validation on
2026-12-06 for `4f0ff991e7d821525bec892138d631569514b32a` (107/107 tests
in 3.215 s) and `2c77a93ad8280a5770ff54fd1e1a8d7bb5b18b17` (108/108 tests
in 3.180 s). Codex compared the archived responses byte for byte with their
sources, parsed the JSON, checked summary and capture consistency, and
verified the report links and staged diff. The revision diff confirmed the
API, storage, classification and GTCI modules stayed identical between the
two tested commits. The Pi checks were reported by the operator.

The LCD character rows blank and the backlight may remain lit. The final run has
no recorded physical result for reset or shutdown during an active consultation.
Terminal logs, SQLite exports, screenshots and video were unavailable.
At the pre-commit check, #29 was open with no comments, assigned to
hugoArenaza-deusto, with Todo, P0 and Sprint 3 in Project KevinSaurel/2.
Blockers #9, #10 and #12 were closed and Done. Next team action is PR review
with the evidence linked. Keep #29 open through review and merge.

## 2026-12-09 UTC — Codex — NP-16 environmental fallback

Commit subject: `feat(weather): add per-field Open-Meteo environmental fallback (Refs #16)`

Branched from updated main at `a3d4a6b`. Live issue and Project reads before
work and commit showed #16 open, In Progress, P1, Sprint 3, assigned to
hugoArenaza-deusto, without comments or formal dependency links. The guide
references acquisition, persistence and dashboard work already merged.

The new weather module and v1 environment route resolve temperature and RH
independently. The API owns the on-demand, bounded-retry cache so a provider
timeout cannot block acquisition or button feedback. Coordinates require
operator configuration. Hardware and sample normalization preserve a usable
DHT sibling on partial returns and retain the invalid quality and error.
Dashboard HTML/JS reports source, time and failure. The station guide, weather
guide, simulated response examples and agent context document the handoff.

Baseline passed 108/108 tests with loopback enabled (the sandbox initially
denied the process test socket). The final suite passed 113/113, including
the new weather regressions and dashboard shell assertions. A public example
query for Bilbao returned the expected Open-Meteo fields, UTC Unix timestamp
and units. Fixture API responses were captured using Flask and temporary SQLite.
Node syntax and staged whitespace checks passed.

Physical Raspberry Pi demonstration, confirmed station coordinates, backoffice
review and PR review remain pending. Follow the controlled DHT failure procedure
in docs/weather.md and use the documented contract for #15 and #18.

## 2026-12-09 UTC — Codex — NP-16 Raspberry Pi validation

Commit subject: `docs(weather): record Raspberry Pi fallback validation (Refs #16)`

The operator's Pi run supersedes the pending DHT11 demonstration in the
previous entry. Added the [validation report](evidence/np-16/README.md) and
updated the weather guide and current handoff. The operator reported 113/113
tests passing on the Pi, Open-Meteo fallback at 11.90 °C and 62% RH, and
recovery to local readings of 22.30 °C and 39% RH. Acquisition and physical
visitor feedback continued during the injected sensor failure.

Codex checked local documentation links, the existing timeout and network
failure regression, and staged whitespace. This documentation update relies
on the operator's Pi run. Physical network loss remains untested. At commit
time #16 was open with no comments or formal dependency links, assigned to
hugoArenaza-deusto, In Progress, P1 and Sprint 3. Backoffice and PR review
remain pending.

## 2026-12-09 UTC — Codex — NP-17 optional MQTT publishing

Commit subject: `feat(mqtt): publish optional live station cycles (Refs #17)`

Started from current main at `9a55d7c` (merged NP-16). GitHub and Project
KevinSaurel/2 showed #17 open, assigned to hugoArenaza-deusto, with no comments,
In Progress, P1 and official Sprint 3. Its formal blocker #8 was closed and
there were no downstream blocking links. Rechecked before commit.

The optional Paho extra and the collector's MQTT worker publish a complete v1
history-shaped cycle. The collector allocates the ID once and hands the cycle
to the worker before SQLite. Existing storage callers can still request an
automatically allocated ID. A single latest-cycle slot bounds pending work and
the network thread owns serialization, socket access and reconnects. README,
the storage and MQTT guides and the agent context document configuration,
delivery limits and the independent subscriber.

Baseline passed 113 tests. All 117 passed after implementation, including four
MQTT regressions, with Mosquitto 2.0.18 and Paho 2.2.0. The independent
mosquitto_sub process received simulated cycles while Flask was down and
persistence was failing. Writes continued during broker downtime, and the
reconnected publisher's cycle matched the SQLite record. A separate cold-start
run captured a QoS 2 message after an initial connection refusal. The formatted
capture is in docs/evidence/np-17/subscriber-cycle.json. Checked the capture's
IDs and simulation mode, documentation links, optional package metadata and
staged whitespace. This host used a temporary loopback broker.

Physical Raspberry Pi acquisition and visitor feedback during broker and storage
failures await the documented Pi procedure. PR review remains pending. Delivery
is best effort and offline cycles may be skipped.

## 2026-12-09 UTC — Codex — NP-17 Raspberry Pi validation

Commit subject: `docs(mqtt): record Raspberry Pi telemetry validation (Refs #17)`

Added the [operator's Pi observations](evidence/np-17/README.md) and updated
the MQTT guide and current handoff to supersede the earlier pending status.
The operator confirmed 117/117 tests passed on the Pi and the subscriber
received telemetry from real sensors every five seconds with Flask stopped.
Sample and classification IDs were consistent. Physical visitor feedback
continued during broker failure. Restarting Mosquitto restored MQTT automatically
while the collector kept running. MQTT and visitor feedback also continued
during a controlled SQLite persistence failure.

Codex checked local documentation links, anchors and staged whitespace. The
test count and hardware outcomes come from the operator's run. The existing
subscriber JSON remains evidence of the separate simulation. At commit time
#17 was open, assigned to hugoArenaza-deusto, with no comments, In Progress,
P1 and Sprint 3. Its blocker #8 was closed. Independent PR review is pending.

## 2026-12-09 UTC — Codex — Issue #20 documentation consolidation

Commit subject: `docs: consolidate release documentation and Wiki sources (Refs #20)`.

On branch `docs/np-20-documentation`, based on `main` at `1e0a7f6`, replaced the
stale root README with a concise project entry point and added `docs/index.md` as
the canonical navigation map. Reworked `docs/architecture.md` as-built, added
requirements/evidence traceability, corrected the current hardware/calibration
status, refreshed `tests/README.md`, and marked the initial backlog and roadmap
as historical rather than current planning. Added documentation conventions to
`AGENTS.md` and the NP-20 handoff to `docs/agent-context.md`. Added concise source
pages and `_Sidebar.md` under `docs/wiki/` for the GitHub Wiki.

This consolidates the documentation around the implementation merged through
NP-17 and later Pi evidence without rewriting original captures or claiming
independent hardware verification. The issue's public requirements were checked
before work and again before commit: #20 remained open/Todo, P0, Sprint 3, assigned
to all three members, with no visible comments or linked Project, and blocking
#22. Current Project fields could not be verified; no status was inferred.

Checks: local Markdown links and anchors resolve; internal Wiki navigation
resolves; editor diagnostics found no errors in the changed Markdown; staged
`git diff --check` passed. Application tests were not run for this
documentation-only change.

Limitations / next: GitHub's API reports Wiki enabled, but its first page and
`.wiki.git` remote do not exist yet; the integrated browser is signed out and
`gh` is unavailable. The content is prepared locally but is not published. Push,
PR creation/review, all three team reviews and one teammate's independent
setup/run reproduction remain outstanding. Do not close #20 until those criteria
have actual evidence.

## 2026-12-09 UTC — Codex — NP-20 branch publication follow-up

Commit subject: `docs: record NP-20 branch publication status (Refs #20)`.

Pushed the primary documentation commit `e20d79d` to
`origin/docs/np-20-documentation` after confirming remote `main` still pointed
to the reviewed base `1e0a7f6`. Git returned the GitHub new-PR URL; no PR was
created. Updated `docs/agent-context.md` to distinguish the published branch from
unpublished Wiki and review work.

Verified the push succeeded, the feature branch tracks its remote and the working
tree was clean before this follow-up. Retried `git ls-remote` for the Wiki; GitHub
returned `Repository not found`. The repository API reports Wiki enabled, but the
first page has not been created. The browser session is signed out and `gh` is
not installed. Re-read #20: it remains open/Todo, P0, Sprint 3, assigned to all
three members, with no visible comments or linked Project and blocks #22. The
public Project page remains HTTP 404. `git diff --check` passed.

The Wiki is not published and the PR, three team reviews, independent teammate
setup/run reproduction and PR review remain outstanding. Do not close #20 until
the required publication and actual human evidence are attached.

## 2026-12-10 UTC — Codex — NP-18 post-merge corrective patch

Commit subject: `fix(monitoring): correct health and recent analytics contracts (Refs #18)`

Reviewed PR #35 against its first parent and based the correction on remote
main at `0921fcc`. GitHub shows #18 closed, P1 and Done in Sprint 3. Issues
#19, #21 and #15 are open and In Progress. Their service, dashboard and
OpenAPI requirements informed the contracts in docs/storage-api.md.

Corrected CPU sampling, shared MQTT endpoint configuration and isolated health
initialization in health.py, mqtt.py, collector.py and api.py. Health now
distinguishes process evidence, acquisition, SQLite reads and recent writes.
Normal persistence provides activity evidence without a second file write.
analytics.py validates observations at acquisition time and uses the stored
water and inclination factors. Dashboard JS and HTML restore environmental
provenance, quality diagnostics, history gaps and expiry handling. Updated the
documentation index, test guide and current handoff.

Before commit, all 126 Python tests passed on Linux including local broker
recovery. The Node dashboard rendering regression, JavaScript syntax and
staged whitespace checks passed. Reviewed the staged paths and checked added
text for credential patterns. Earlier Firefox simulation exercised the six
dashboard endpoints and rendered a partial window with operational SQLite.
New and updated tests cover analytics fixtures, startup and monitoring failure,
health evidence and dashboard rendering.

Personal review and Raspberry Pi validation remain pending. Compare health
snapshots with Pi OS, exercise controlled broker and storage failures during
visitor feedback, and capture the hardware dashboard. Publisher delivery still
requires subscriber evidence. NP-19 owns service deployment and reboot tests.

## 2026-12-10 UTC — Codex — NP-18 Raspberry Pi hardware validation

Commit subject: `docs(monitoring): record Raspberry Pi validation of PR #37 (Refs #18)`

The station operator's PR #37 hardware run supersedes the pending Pi checks
in the preceding entry. Recorded the run in docs/evidence/np-18/README.md,
linked it from the documentation index and storage/API guide, and updated
the handoff in docs/agent-context.md. The operator reported 126/126 Python
tests passing in grove_env, physical acquisition and valid LTCI, device health
consistent with Pi OS, acquisition continuing through SQLite write failure
and subsequent persistence recovery, MQTT broker failure detection and
automatic publication recovery, and a visual check of the hardware dashboard,
environmental provenance and analytics.

Codex checked local documentation link targets and staged whitespace. The test
count and physical observations come from the operator. Codex did not rerun
the application suite for this documentation change. GitHub and Project 2
showed #18 closed/Done (P1) and #14 open/In Progress (P0), both in Sprint 3.
NP-14 still needs a same-interval numerical CPU utilisation comparison and
physical button-triggered LCD, LED bar and buzzer observations during the
SQLite and broker failures. PR #37 remains open for review.

## 2026-12-10 UTC — Codex / Hugo / ChatGPT — NP-15 OpenAPI

Commit subject: `docs(api): add OpenAPI specification (Refs #15)`

Added a concise OpenAPI 3.1.2 reference covering all eleven station
REST operations, reusable response schemas and representative examples.
Added contract validation tooling and updated documentation links.

The final local validation confirmed all eleven routes, 72 schema-valid
Flask responses and matching examples for 38 operation/status pairs.
Whitespace checks passed. The earlier revision passed 126 Python tests.
No application behavior was modified.

The specification was simplified to prioritize readability and Swagger UI
consumption. Swagger publication, Wiki publication and PR review remain
pending.

## 2026-12-10 UTC — Hugo / ChatGPT — Swagger UI

Commit subject: `docs(api): integrate Swagger UI (Refs #15, #22)`

Integrated official Swagger UI into the Flask application at /docs,
using the existing OpenAPI specification served at /openapi.yaml.

Updated the README and excluded documentation routes from REST
contract coverage checks. Interactive requests are restricted to GET
methods to prevent accidental modifications to recorded trail points.

Validated on Raspberry Pi:
- Both documentation routes returned HTTP 200.
- Browser rendering was confirmed by the operator.
- All 11 REST operations remain covered.
- 72 Flask responses passed schema validation.
- Examples matched for all 38 operation/status pairs.

No additional runtime Python dependencies were introduced.
Swagger UI assets require browser Internet access.
The specification is served from the repository checkout.

PR review and merge remain pending.

## 2026-12-10 UTC — Codex — NP-22 academic delivery documentation

Commit subject: `docs: streamline the academic delivery documentation (Refs #22)`

Reworked the root README as a short overview with a commented tree and two
documentation entry points. Added docs/README.md and docs/guides/development.md,
with docs/index.md forwarding existing entry and evidence links. Expanded
docs/architecture.md to cover all 16 Python modules and the launch commands.
Moved station setup to the development guide and updated the Wiki source links.
Used the requested Telemetry Connector structure and writing conventions from
the delivery brief because the named reference project could not be identified.

Based the branch on live main at `a6ccf87`, including merged OpenAPI and Swagger
UI. GitHub and Project 2 were checked before the work and before committing.
Issue #22 was open with all three team members assigned and no comments.
Project 2 showed In Progress, P0 and Sprint 3, matching the milestone. Formal
blockers #5, #15 and #20 were closed, while #14 was open. Project 2 reported
private visibility. The public Wiki URL redirected to the repository and the
Wiki SSH remote returned `Repository not found`. Wiki access remains unverified.

Verified 102 local Markdown links and anchors, coverage of every Python package
module, shell launcher syntax and staged whitespace. The Python suite ran 126
tests with 125 passing and the Mosquitto integration test skipped because its
executables were unavailable. The Node dashboard regression and syntax check
passed. The documented collector and API started in simulation with a temporary
database and loopback port. The dashboard, status, Swagger UI and OpenAPI YAML
returned HTTP 200. No physical Pi validation was performed for this change.

The work is a documentation contribution to #22. Team review, public Wiki and
Project access, #14 validation, and final release and submission remain outside
this commit.

## 2026-12-10 UTC — Codex — NP-22 documentation folders

Commit subject: `docs: group delivery documents by topic (Refs #22)`

Grouped the documentation by subject under docs/architecture, docs/guides,
docs/reference and docs/project. Moved the calibration analysis beside the
original NP-07 evidence. The central index and required handoff and log paths
stay at docs/ level. Updated references in the indexes, guides, Wiki source
pages, evidence and historical notes, AGENTS.md, and the calibration launcher
and dependency file. The change addresses the user's request to reduce loose
documents at the top level and keeps the existing topics recognizable.

GitHub and Project 2 were checked before the work and before committing. Issue
#22 remained open with no comments and the three team members assigned. Project
2 showed In Progress, P0 and Sprint 3. Formal blockers #5, #15 and #20 were
closed and #14 remained open. Live main was still at `a6ccf87`.

Verified 264 Markdown link destinations and anchors, including main-branch
repository targets in the Wiki sources. The moved proposal PDF kept its
original SHA-256. Shell syntax and staged whitespace checks passed. This
change updates paths and the calibration setup message. The application suite
and physical station checks were not repeated.

Bookmarks outside the repository to moved flat paths may need updating. The
central index remains the entry point. Publication and team review are pending.

## 2026-12-11 UTC — Codex — NP-22 final delivery Wiki revision

Commit subject: `docs: improve final project wiki (Refs #22)`

Hugo Arenaza committed the revision as `7cdd285` on
`docs/np-22-wiki-final-delivery`, based on GitHub main at `7316d3d`.

Revised the eight pages in [docs/wiki/](wiki/) for readers new to NaturePath.
Kept the sidebar and wiring assignments, the locally added API operations and
Swagger UI notes, and the NP-15 and NP-18 evidence links. Added a Mermaid
architecture diagram, explained the LTCI score and incomplete GTCI coverage,
and documented launch commands, service ports and troubleshooting. The current
dashboard is read-only, five-point captures use REST, and no systemd service
units are committed.

Verified 46 Markdown links, all eight sidebar entries, repository file anchors,
and HTTP 200 responses for 33 public Wiki and repository URLs. Compared the
eleven documented REST operations against Flask and OpenAPI and checked that
all eight original wiring rows were retained. Whitespace checks passed.
Mermaid was reviewed statically. Application tests and physical checks were
outside this documentation pass.

The [published Wiki](https://github.com/KevinSaurel/NaturePath/wiki) and its
Git remote were verified at the time of the revision, superseding the
10 December access limitation. The source branch is now on GitHub at
`7cdd285`. The branch had no pull request when checked. The separate Wiki
repository still points to `e213c72`, so publishing the revision remains
pending. Issue #22 remains open with all three team members assigned and no
comments. The private Project 2 lists it as In Progress, P0 and Sprint 3.
Formal blockers #5, #15 and #20 are closed, and #14 remains open.

Next action after authorization is to publish the reviewed draft and check the
rendered Mermaid diagram in the Wiki. End-to-end release validation remains
tracked separately in #14.

## 2026-12-11 UTC — Codex — NP-22 agent record

Commit subject: `docs: record final Wiki revision (Refs #22)`

Committed the handoff above in `docs/agent-log.md` at the user's request to
preserve the checked distinction between the pushed source revision and the
published Wiki. Rechecked issue #22, its dependencies and Project 2 before
committing. The whitespace check passed. The commit only changes the agent
log. Application tests were not run. This log commit is local, and the Wiki
revision still awaits publication.

## 2026-12-11 UTC — Antigravity — NP-21 three-view trail map and backoffice UI

Commit subject: `feat(backoffice): implement three-view trail map and multipoint demo UI (Refs #21)`

Replaced the single-page NP-11/NP-18 dashboard with the three-view NP-21
operator backoffice (`Trail overview`, `Station monitoring`, `System health`) in
`src/naturepath/templates/monitoring.html`,
`src/naturepath/static/monitoring.css` and
`src/naturepath/static/monitoring.js`, and extended
`tests/monitoring_dashboard.cjs` and `tests/test_monitoring_dashboard.py`.
Reused the existing Flask REST routes without adding backend logic or mixing the
separate calibration app. Kept backend rules authoritative over mockups: omitted
the unsupported `Clear point` control, avoided displaying soil moisture as a
percentage, enforced matching `sample_id` between `/api/v1/status` and
`/api/v1/measurements` before enabling capture, added an offline SVG schematic
and textual point selector fallback when Leaflet or OSM tiles are unavailable,
implemented the 6-variable 100-cycle analytics chart selector without averaging
LTCI, included Raspberry Pi uptime in `System health`, and kept the experimental
safety disclaimer visible.

Issue #21 requirements (`P0`, Sprint 3, mandatory reviewer `@hugoArenaza-deusto`)
were inspected from screenshots supplied by the user; live GitHub Project v2
custom fields and issue comments could not be verified directly because `gh` is
not installed and no GitHub plugin is connected. Branch
`feat/np-21-multipoint-backoffice` is rebased onto `origin/main` at `03eab8d`.

Checks run: `node --check src/naturepath/static/monitoring.js` passed;
`node --test tests/monitoring_dashboard.cjs` passed 2/2 tests (Node v24.11.0);
a Node cross-check confirmed all 90 DOM element IDs referenced by
`monitoring.js` exist in `monitoring.html`. Python is not installed on this
Windows environment, so `tests/test_monitoring_dashboard.py`, the Python test
suite, live Flask rendering, browser Leaflet rendering and physical Raspberry Pi
5 demonstration were not run.

Next steps: run the Python test suite (`unittest`) on the Pi or a Python 3.11+
environment, complete the physical Raspberry Pi multipoint demo and capture
screenshots, and submit the PR for mandatory review by `@hugoArenaza-deusto`
before merging or closing #21.

## 2026-12-11 UTC — Codex — Operator dashboard and demo launcher

Commit subject: `feat(demo): integrate multipoint dashboard and MQTT launcher (Refs #21, #17)`

Rebuilt the three monitoring views and added local trail artwork and favicon.
The Flask API now supplies paired live readings, recorded point summaries and
analytics series from consistent snapshots. OpenAPI, regression tests and the
[Firefox simulation evidence](evidence/np-21/README.md) cover these contracts.
The shared station launcher starts or reuses Mosquitto for the demo, preserves
the demo database and exposes publisher observations to System health. The
development launcher keeps its separate database and opt-in MQTT behavior.

During implementation the full Python suite passed 129 tests, including actual
Mosquitto subscriber delivery, broker loss, restart and SIGINT. Four Node
dashboard regressions passed. The OpenAPI validator checked 73 responses on 11
routes and reproduced all 38 operation/status examples. Firefox exercised both
maps, capture, replacement, reset, GTCI, analytics and stale/offline states.
The staged whitespace check passed before committing. Project 2 lists NP-21
In Progress and NP-17 Done. Physical demonstration on the Pi and the mandatory
teammate review on PR #41 remain pending.


## 2026-12-11 UTC — ChatGPT — final documentation consolidation

**Planned commit:** `docs: consolidate final NaturePath documentation (Refs #22)`

**What:** Consolidated README, architecture/module guide, operational references, Wiki sources and academic traceability. Added operator-reported NP-14 integration summary; preserved original evidence. No application source or API schema changes.

**Checks:** Documentation anchors for replacements, module inventory, Python syntax and selected local links checked; git diff --check passed. Python tests: exit 0. OpenAPI: exit 0. Dashboard regression: exit 0. Dashboard syntax: exit 0.

**Remaining:** Review diff, reconcile any failed checks (especially OpenAPI), verify separately published Wiki and Project, obtain teammate review and release approval. No commit, push or release performed by this script.
