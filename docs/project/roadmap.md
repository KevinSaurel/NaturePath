# NaturePath implementation roadmap

26 November 2026 coordination update: the live
[GitHub issues](https://github.com/KevinSaurel/NaturePath/issues) and their official
milestones now provide the team schedule. This explicitly corrects the earlier
local assumption that the delivery date was unconfirmed. Issue/Project state must
be reread before each task and commit; this document is not a live board mirror.

| Official milestone | Dates recorded in GitHub | Coordination outcome |
| --- | --- | --- |
| Sprint 1 | 3–17 November 2026 | Repository, backlog, architecture and hardware checks |
| Sprint 2 | 17 November–3 December 2026 | Real sensing → storage → visualisation; live review on 3 December ([#13](https://github.com/KevinSaurel/NaturePath/issues/13)) |
| Sprint 3 | 3–11 December 2026 | Complete MVP, documentation and tagged submission ([#22](https://github.com/KevinSaurel/NaturePath/issues/22)) |

Issue #22 records a 15-minute live demonstration during the week of 14 December.
These dates were read from GitHub and are not independently verified against an
additional assessment brief. The four technical stages below are implementation
increments, not official sprints.

> **Historical planning document:** baseline 12 November 2026, last reconciled
> with GitHub on 26 November. The planned steps and open questions below are not
> a live status mirror and some were superseded by later implementation/evidence.
> Use [GitHub Issues](https://github.com/KevinSaurel/NaturePath/issues) and the
> [Project board](https://github.com/users/KevinSaurel/projects/2) for current
> priorities and status. See the [release documentation index](../index.md) for
> current contracts and evidence.

## Outcome and scope

A visitor presses a button at a trail entrance and receives understandable local
feedback about environmental conditions through an LCD, LED and buzzer. The Pi
collects real readings, computes an experimental condition index, stores history
and serves a local HTTP API and monitoring dashboard.

The product must help people decide whether to spend time outdoors without
requiring a smartphone. The dashboard supports monitoring and maintenance; the
physical indicator is the main visitor interface.

The team reported the sensors and actuators listed in [hardware.md](../architecture/hardware.md).
The current implementation integrates soil moisture, water, ambient temperature/
humidity and inclination with the LCD, LED bar, buzzer and button. Operator-
reported Pi tests and the remaining uncertainties are linked from the
[evidence index](../index.md#evidence-and-limitations). Availability or a configured
port map alone does not establish a component revision or independent wiring audit.

The submitted proposal's minimum acceptance criteria remain the baseline. Water,
ambient sensing and inclination extend the original moisture-first MVP using the
hardware now available. Open-Meteo adds forecast context. LoRaWAN, solar power,
multi-node infrastructure, cloud platforms and learned anomaly detectors remain
extensions. Local MQTT is now explicitly planned as P1 Sprint 3 work in
[#17](https://github.com/KevinSaurel/NaturePath/issues/17), after the core vertical
slice. This corrects its earlier blanket classification as an unplanned extension.

## Verified implementation and evidence

- The project targets Raspberry Pi 5 and Python 3.11+; the operator-reported Pi
   environment is Python 3.13.5 with the existing `~/grove_env`.
- Initial HAT ADC setup at `0x08` and the Grove backend check were reported as
   passing. See [hardware setup](../architecture/hardware.md).
- Real calibration data and its uncertainty are archived in the
   [NP-07 report](../evidence/np-07/calibration-results-2026-11-29.md).
- Operator-reported Pi verification covers persistence/API (#10), visitor
   feedback and recorded trail (#23), weather fallback (#16), and MQTT (#17).
   Each report distinguishes actual observations from automated or simulated checks.
- The full evidence map and remaining reproduction/review gaps are in the
   [documentation index](../index.md#evidence-and-limitations).

## Alignment with the labs

Source archive: `~/IoT_labs_y_proyecto_contexto.zip`. Teaching materials were
reviewed locally; the archive and its nested Git repository are not copied into
this project. No separate Lab 2 handout is present in the archive.

| Source | Reuse in NaturePath | Adaptation |
| --- | --- | --- |
| Lab 1 and references to Lab 2 | Pi setup, network identity, SSH/VNC | Keep the working Pi installation; verify access from the demo laptop |
| Lab 3, sections 4–6 | Scheduling, logs, GPIO and button debounce | Use systemd for long-running services; use confirmed GPIO assignments |
| Lab 4, sections 2–3, pp. 2–5 | Pi 5 environment, ADC address, one-module tests | Keep the working `0x08` setup and test actual project modules |
| Lab 4, section 4, pp. 5–6 | Flask, JSON, LAN binding and HTTP codes | Implement the proposal's routes; serve acquired readings rather than reading hardware per request |
| Lab 5, sections 1.3–1.4, pp. 3–4 | `weather.py`, `requests`, a single hardware access layer | Use Open-Meteo and a shared sensor adapter; retain timestamps, units and per-sensor quality |
| Lab 5, sections 3.3–3.4, pp. 10–11 | Historical panels, network recovery, systemd | Start with Flask + SQLite; platform publishers are optional adapters |
| Lab 6, sections 1–5, pp. 3–6 | Recording, fault labels, temporal windows and evaluation | Basic validity/freshness checks first; train models only after real data exists |

The Lab 5 flat numeric payload is useful for telemetry platforms. The main project
API also needs metadata such as node ID, UTC timestamps, units, classification
reasons and sensor availability. An eventual publisher can flatten this richer
record without changing the hardware layer.

## Original delivery order (historical)

The four increments below preserve the implementation plan written before the
current vertical slice existed. They are not active checklists or official
sprints. Several items are now implemented and evidenced; use the live issue
tracker for open work and the [requirements page](requirements.md) for the
current evidence summary. The capture-deletion work supports #7 but does not
by itself complete that issue's physical/reproducibility criteria.

### Increment 1 — Real sensing and the first complete software path

1. Record exact models, port labels, I2C addresses and button polarity in
   [hardware.md](../architecture/hardware.md). Distinguish BCM GPIO numbers from physical header pins.
2. Stop any old lab scripts that own project pins. Verify one module at a time
   using the Lab 4 pattern, with a bounded test and output cleanup.
3. Create configuration for channels, pins, I2C addresses, sampling intervals,
   node identity and calibration. Do not hard-code lab example ports.
4. Implement the hardware adapter with timestamped readings, raw values, units
   and explicit errors. Start with soil moisture, then add water, ambient sensing
   and the actual accelerometer driver.
5. Record dry, damp and wet reference readings. Keep raw ADC readings; ADC voltage
   percentage is not calibrated soil water content.
6. Build the first vertical slice: real moisture → provisional configurable
   classification → `GET /api/moisture` and `GET /api/status` JSON.
7. Add a clearly identified simulated adapter for repeatable software tests when
   physical modules are unavailable. Never switch to simulation silently.

**Done:** a laptop can retrieve real moisture and status from the Pi, each installed
sensor has a recorded individual test, and invalid mandatory data yields
`unavailable`. Thresholds remain explicitly provisional until validated.

**Human input needed:** models and wiring, physical module tests and calibration samples.
**Coding work:** configuration, adapters, sample model, initial rules and minimal API.

### Increment 2 — Condition analysis and visitor feedback

1. Add calibrated moisture and water rules, ambient context and inclination.
   Decide how combined conditions escalate the result using measured scenarios.
2. Calibrate the accelerometer at a known reference angle and install it in a
   fixed orientation representing the monitored surface. Document that a loose
   or handheld module does not measure the trail's slope.
3. Separate environmental condition (`good`, `caution`, `poor`, `unavailable`)
   from sensor quality and degraded context. A missing forecast must not erase
   a valid local reading; a failed mandatory sensor must not produce `good`.
4. Include reasons for each classification. Add hysteresis or a short persistence
   rule to avoid flickering around a threshold. Validate boundary transitions.
5. Implement LCD text, explicit LED bar masks, short buzzer patterns and button
   debounce. Make status understandable without relying on colour alone.
6. Ensure bounded buzzer duration and release resources on shutdown. Avoid
   blocking sensor acquisition while showing messages or playing feedback.

**Done:** pressing the button presents the latest measured condition physically;
controlled dry/wet/water/inclined scenarios produce explainable results, including
sensor failure and recovery. No final numeric threshold is invented without data.

**Human input needed:** mounting/reference angles, calibration observations and confirmation
that LCD text, LED and buzzer are understandable.
**Coding work:** sensor fusion, decision reasons, stability rules and actuator control.

### Increment 3 — Persistence, weather and monitoring

1. Store measurements, condition, quality, reasons, UTC timestamps and calibration
   version in SQLite. Define bounded retention and CSV export for evidence.
2. Finish the proposed REST routes: `/api/moisture`, `/api/water`,
   `/api/environment`, `/api/inclination`, `/api/status` and `/api/all`.
   Add a bounded history query and health endpoint for monitoring.
3. Define schemas and HTTP errors consistently, including unsupported routes,
   unavailable data and invalid history parameters. Use JSON `null` for missing
   values rather than presenting fabricated zeros as measurements.
4. Query Open-Meteo using configured coordinates. Cache forecasts, set a timeout,
   back off after failure and expose source, update time and freshness.
5. Keep outdoor forecast estimates distinct from local ambient measurements.
   Add rainfall context only through explicit, testable rules.
6. Implement a local Flask dashboard with current status/reasons, latest readings,
   a history chart and hardware/weather freshness. Include Open-Meteo attribution.
   The dashboard must continue showing stored/local data when Internet fails.

**Done:** SQLite survives restart, the API agrees with the physical indicator,
and a laptop on the LAN can inspect the current condition and historical readings.
A weather timeout does not block local sensing or indicators.

**Human input needed:** monitored location/coordinates and access to a second device on the LAN.
**Coding work:** storage, REST contract, weather client/cache and dashboard.

### Increment 4 — Autonomous operation, validation and demonstration

1. Package reproducible installation and configuration instructions for this Pi.
2. Run acquisition and web serving under systemd with the correct venv, working
   directory, logs and restart policy. Use a suitable WSGI server for the deployed
   API; do not rely on the Flask development reloader.
3. Give one acquisition process ownership of GPIO. Web workers must not start
   extra sensor loops. Verify SQLite access across the service boundaries.
4. Test reboot, process failure, stale readings, unavailable weather and temporary
   network loss. Demonstrate sensor failures through controlled software error
   injection; do not unplug powered Grove modules to create a failure.
5. Record a continuous run of at least 30 minutes as an engineering target inspired
   by Lab 5. Keep readings, logs, API examples and screenshots as evidence.
6. Validate the full loop against the proposal's acceptance criteria and document
   calibration limits. Compare observed readings and displayed results.
7. Run the proposed 10–15-person comprehension/usefulness check if feasible:
   target 80% correct interpretation and 70% positive feedback.
8. Prepare a short demonstration: ordinary conditions → changed moisture/water
   or inclination → physical feedback → matching API/history → failure handling.

**Done:** the system starts without a developer terminal, recovers from failures,
and demonstrates sensing → analysis → physical action → HTTP/history.

**Human input needed:** physical scenarios, reboot/demo supervision and participant feedback.
**Coding work:** deployment units, recovery behaviour, meaningful automated tests and documentation.

## Current human verification needs

The operator-reported hardware evidence is not a substitute for the NP-20 team's
independent setup/run reproduction and three member reviews. Record those checks
against [issue #20](https://github.com/KevinSaurel/NaturePath/issues/20). Preserve
the experimental calibration limits, confirm the final monitored coordinates,
and perform the proposal's user comprehension study only if the team can run it
and record real results. Do not infer completion from this historical plan.

## Architecture that supports later extensions

```text
Grove drivers → acquisition → validated sample → classification → LCD / LED / buzzer
                     ↑                              ↑  ↓
                  config         cached Open-Meteo ──┘  SQLite → Flask API → dashboard
```

Interfaces should let storage and publishers consume the same validated readings.
Keep sensor access, classification and transport separate without introducing a
cloud dependency into the local feedback loop.

After the core vertical slice, follow the live issue priorities. Local MQTT is
already scheduled as P1 in Sprint 3; the other extensions need a demonstrated need:

1. **MQTT:** publish measurements and health from an adapter; use a local broker
   for campus demonstrations. Lab 5 warns that outbound MQTT ports can be blocked
   on campus, so test the actual network rather than assuming cloud connectivity.
2. **Platform:** add one of InfluxDB/Grafana, ThingsBoard or ThingSpeak if needed;
   do not deploy all three. Accounts/tokens are needed only for the chosen path.
3. **Edge health detection:** reuse Lab 6 recording, training and evaluation with
   actual project data. A stable moisture value is not automatically a frozen
   sensor, and naturally wet soil is not a sensor fault. Keep device health separate
   from trail condition. Never present CPU temperature as ambient temperature.
4. **Distributed outdoor nodes:** investigate microcontrollers, LoRaWAN, power,
   enclosures and coverage after the local data model and use case are validated.

## Acceptance gate

- [ ] Real, calibrated readings from the installed project sensors.
- [ ] Explainable condition index and `unavailable` handling.
- [ ] LCD, LED, buzzer and button verified physically.
- [ ] HTTP JSON routes accessible from another device.
- [ ] SQLite history and a monitoring dashboard with current and past values.
- [ ] Weather provenance, cache and graceful loss of external context.
- [ ] Autonomous startup and controlled failure/recovery demonstration.
- [ ] Evidence, known limitations and visitor comprehension documented.

These gates establish an end-to-end MVP. Additional lab deliverables and proposal
presentation requirements remain separate unless the teacher explicitly combines them.
