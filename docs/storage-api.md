# Local station storage and REST API

## Start a simulated station

Use a Linux development computer with Python 3.11+ and run from the repository root.
Install the project once. The simulator uses no GPIO, Grove, DHT or I²C devices.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

In terminal A run the station. In terminal B run the API from the same directory.

```bash
# A
NATUREPATH_MODE=simulation .venv/bin/python -m naturepath.collector
```

```bash
# B
NATUREPATH_MODE=simulation .venv/bin/python -m naturepath.api --host 0.0.0.0 --port 5000
```

Use Ctrl-C in each terminal to stop that process. The API can start first and
will recover when the collector creates its database. Bind to a local interface
for a trusted LAN demonstration. Serve the dashboard on the same origin or proxy
the API there. The development server has no authentication or TLS.

| Setting | Default | Meaning |
|---|---|---|
| `NATUREPATH_MODE` | `hardware` | Accepts `hardware` or `simulation` in both processes. |
| `NATUREPATH_DB_PATH` | `data/naturepath.db` or `data/simulation.db` | Local SQLite path selected by mode. Set identically in both terminals when overriding. |
| `NATUREPATH_MAX_AGE_SECONDS` | 86400 | Positive integer, maximum ordinary sample age at pruning time. |
| `NATUREPATH_MAX_SAMPLES` | 10000 | Positive integer, maximum ordinary samples. |
| Collector `--interval`, `--node-id` | 5 seconds, `naturepath-01` | Cadence and physical station label from #8. |
| Collector `--profile` | `docs/evidence/np-07/profile.json` (hardware), `docs/examples/simulation-profile.json` (simulation) | Calibration identity and level vector. The simulator has synthetic ADC bands bound to its fixture hash. LTCI reports profile/domain incompatibility via its reasons. |
| API `--host`, `--port` | `127.0.0.1`, 5000 | Use the Pi's LAN address or `0.0.0.0` for access from another device. |

## Ownership and persistence

The collector shares one device and lock between periodic acquisition and visitor
feedback. It starts with idle outputs, classifies each new sample using
LTCI v1.2 and persists that exact sample/result pair. Live feedback uses the current
classification. Recorded feedback uses the trail summary described below.
The acquisition JSONL CLI and calibration workbench keep their own entry points.
Run one station collector. The hardware lease excludes a second GPIO owner.

When [MQTT publishing](mqtt.md) is enabled, the collector assigns the cycle UUID
before handing the cycle to the publisher and writing it to SQLite. A subscriber
can therefore receive a cycle even when a write fails.

SQLite schema version 3 extends the four NP-10 tables.

| Table | Identity and data |
|---|---|
| `station` | Singleton acquisition mode, checked on every database connection. All samples inherit this provenance. Both write and read fail on a mode mismatch. |
| `samples` | UUID text primary key, physical node ID, original UTC timestamp, numeric time for ordering/ranges, retention flag, remaining sample metadata as JSON (schema version, level reference and calibrated tilt). |
| `readings` | Primary key `(sample_id, sensor)`. Each row stores the sensor contract as JSON, including named values, units, measurement time, validity, quality and error. |
| `classifications` | Primary key `sample_id` is also its immutable classification ID. One row per sample stores the filterable field `state` and the remaining LTCI fields as JSON, including the algorithm version, profile hash, evaluation time, validity deadline, score, factors, reasons and quality. |
| `trail_captures` | One row per captured `point_id` (primary key), with a unique `sample_id` foreign key (`ON DELETE RESTRICT`), UTC confirmation time `captured_at` and `previously_retained` (0 or 1). |

The readings and classifications tables have foreign keys with cascading deletion. Node, timestamp
and mode in the classification response come from its parent cycle. A new sensor
requires a new reading row. Two time indexes support newest-first access and
pruning ordinary samples. Unsupported schema versions are rejected.

The collector opens one WAL write transaction per cycle with a 100 ms SQLite
lock timeout. A persistence failure logs the affected timestamp and error. The
failed cycle has no retry queue. The next cycle opens a fresh connection. Missed
acquisition deadlines follow #8's skip policy. GET routes open SQLite with
`mode=ro` and a single read snapshot per request. Use a local filesystem with
WAL/shared-memory support and access to SQLite's sidecar files.

Both retention limits run on every successful acquisition write. Rows exactly at the age
cutoff survive the age check. Quantity is counted after age pruning, newest
first, with ID as the tie-breaker. While collection is stopped, pruning pauses
and the API continues to evaluate freshness against the clock. Pinned samples are outside both ordinary quotas.

The first successful writer checks the station mode and migrates v1 or v2 to
`user_version=3` in the same transaction. NP-10 (v1) starts with an empty trail.
For v2, each sample associated with exactly one point keeps that association and
pin. Its `captured_at` is null because v2 did not record confirmation time.
If several points shared a sample, its actual location is ambiguous. Those
points require fresh captures. The migration clears all such associations and
restores the sample's prior retention flag. It leaves acquisition history intact.
Before migration, read-only trail requests expose the same unambiguous captures.
Only the collector can create a database.
Capture and reset open an existing file for writing. They use `BEGIN IMMEDIATE`
to serialize with pruning and other operators. Capture checks the exact sample
and original UTC deadline inside that transaction, replaces the association and
pins the sample. Replacement and reset restore the original retention flag after
the last reference is removed. Reset leaves history in place for ordinary pruning
on subsequent collection. Neither operation modifies acquisition or classification
payloads. A failed operation rolls back the association and flags together.

## JSON contract

The station monitoring routes below use GET, return JSON and disable HTTP caching. The original acquisition
and classification timestamps are UTC ISO 8601 strings. Sensor units remain
keyed by field, including ADC counts and mV. Every success or error identifies
the database mode. Historical quality fields describe acquisition time.

| Route under `/api/v1` | Successful response |
|---|---|
| `/status` | `{mode,state,score,stale,current,last_known}`. A valid LTCI result is current through its inclusive `valid_until` deadline. An unavailable result has null score and `valid_until`. Its reasons remain in `current` with `stale=false` through two acquisition intervals after `sample_timestamp`, using the interval stored in that result. Once the applicable limit passes, state is `unavailable`, score and current are null, stale is true and last_known contains the full original result, including its IDs, timestamps and original `valid_until`. |
| `/measurements` | Latest acquisition v1 sample plus `sample_id`. Every sensor has its stored record and `stale_now`, evaluated at request time. Inspect `valid`, `quality` and `stale_now` together. Missing/invalid readings preserve their fields, nulls and errors. |
| `/environment` | Effective temperature and humidity with per-field source, age status, fallback flag and UTC observation time. See the [NP-16 contract](weather.md). |
| `/measurements/{sensor}` | Same sample metadata, with `sensor` and `reading` in place of `sensors`. Names include moisture, water, environment, accelerometer and button. Lookup uses only the newest sample. |
| `/history` | `{mode,cycles:[{sample,classification},…]}`. Original records ordered by sample time descending, then ID descending. No live freshness decoration. An empty selection returns 200 with an empty list. |
| `/analytics` | [Recent analytics](#recent-analytics) for the latest 1–100 cycles. |
| `/system/health` | [System health](#system-health) for the device and station components. |

History accepts `limit` (default 100, range 1–500), inclusive `start` and `end`
(ISO date-time with a timezone), `node`, `sensor` and `condition` (good, caution,
poor, unavailable). Filters combine with AND. Sensor selects complete cycles
containing that sensor, including failed readings. Condition selects the
classification as originally evaluated. Unknown, empty, repeated and out-of-range
parameters or reversed ranges return 400. Apart from history and analytics, routes accept no query
parameters. The proposal's unversioned monitoring routes were never released;
the [OpenAPI specification](../openapi.yaml) describes the released v1 routes. Calibration
workbench endpoints run separately on their existing port.

Errors have `{mode,error:{code,message}}`. Codes include `invalid_query` (400),
`no_samples` (404 for latest reads of an initialized empty DB), `sensor_not_found`
(404), `not_found` (404), `method_not_allowed` (405) and `database_unavailable`
(503 for a missing file, database access failure or incompatible mode/schema).
An expired or intrinsically unavailable persisted classification returns 200.

```bash
base=http://127.0.0.1:5000/api/v1
curl -fsS "$base/status"
curl -fsS "$base/measurements"
curl -fsS "$base/measurements/moisture"
curl -fsSG "$base/history" --data-urlencode node=naturepath-01 --data-urlencode sensor=water --data-urlencode limit=3
curl -fsSG "$base/history" --data-urlencode 'start=2026-01-01T00:00:00+00:00' --data-urlencode condition=good
curl -si "$base/history?limit=501"
```

## Recent analytics

`GET /api/v1/analytics` accepts one optional ASCII integer `limit` from 1 to 100
(default 100). The mode-bound history query selects the newest cycles before any
quality checks. A successful response contains `mode`, `computed_at` (UTC),
`window_size` (requested limit), `cycle_count`, `window_status` (`empty`,
`partial`, `full`), `time_range` and a human-readable `stale_handling`.
`time_range.start/end` are the earliest/latest acquisition times across **all**
selected cycles. Its `duration_seconds` is zero for one instant. All three are
null for an empty window. An initialized empty database returns 200. Invalid
queries return 400 and database failures return 503 with the standard error body.

`metrics` maps each key below to a numeric summary. `items` lists the same
objects for table rendering. Each has `metric`, `label`, `sensor`, `field`,
`unit`, `total_cycles`, `valid_count`, `excluded_count`, `available`, `status`
and `mean/median/min/max` rounded to two decimals. Zero valid values yield four
nulls, `available=false` and `no_valid_values`. Otherwise the status is `ok`.

| Metric | Stored quantity | Unit |
|---|---|---|
| `ambient_temperature`, `ambient_humidity` | Local DHT observations (synthetic equivalents in simulation) | °C, %RH |
| `soil_moisture_raw`, `water_level_raw` | ADC readings | count |
| `soil_moisture_mv`, `water_level_mv` | ADC voltage | mV |
| `station_tilt_deg` | Original accelerometer tilt | deg |
| `calibrated_inclination` | Classifier's validated inclination factor | deg |

Only finite, compatible observations within their maximum age **at acquisition**
contribute. The recorded reading must be valid and fresh, with one per-field
exception for a partial DHT pair: the surviving field can contribute at its
original time. The weather endpoint's estimates never enter this window.

`ltci.distribution` counts stored states (`good/caution/poor/unavailable`).
`valid_count` counts classified cycles and `excluded_count` counts unavailable
ones. `surface_water` reports `detected_count`, `valid_count`, `excluded_count`,
`detected_percent` and `unit` (%). Its denominator counts valid raw water
observations with a stored DETECTED or NOT_DETECTED factor, including cycles
where another input prevented a complete LTCI. The percentage is null for a
zero denominator. Both summaries use the same window and calibration decisions
as the stored cycles.

## System health

`GET /api/v1/system/health` takes no parameters (invalid query: 400). Collection
is on demand in each API process. HTTP 200 includes `mode`, `status`, `metrics`,
`services`, `collected_at` (UTC), `cached`, `stale`, `age_seconds`,
`interval_seconds` and `stale_after_seconds`. A monitoring failure can add
`error` and leave timing fields null. Clients should render unavailable values
explicitly. A cached snapshot describes conditions at its collection time.

| Metric key | Values and semantics |
|---|---|
| `cpu_temperature` | SoC thermal-zone millidegrees converted to `celsius` (°C). |
| `cpu_load` | `cpu_percent` is the busy fraction (0–100%) between two aggregate Linux CPU tick observations. Idle includes iowait. Guest ticks are already included in user/nice. First observation, counter reset, no elapsed ticks or failed read yields null. Independent `load_1m/5m/15m` are load averages in tasks. `cpu_count` counts logical CPUs. |
| `memory` | `used_mb/total_mb/available_mb` in MiB and `used_percent`, from /proc/meminfo. |
| `disk` | `used_gb/total_gb/free_gb` in GiB and `used_percent` on the database directory filesystem. |
| `uptime` | `uptime_seconds` and `uptime_formatted` from /proc/uptime. |

Metrics carry `collected_at`, `available` and `status` (ok/unavailable). Missing
fields and nulls represent unavailable measurements. For `cpu_load`, availability
refers to utilisation; load averages can still be present during warm-up.

| Service key | Evidence at `checked_at` (UTC) |
|---|---|
| `api` | `running` identifies the responding process. A collected snapshot includes its PID. |
| `collector` | `status` is running/stopped/unavailable from a configured, loaded systemd unit. `systemd_state` carries the observed unit state. Independently, `acquisition_status` is operational/stale/unavailable based on `last_cycle_at`, `age_seconds` and `node_id` from the newest usable persisted sample or matching heartbeat. |
| `sqlite` | `readable` means a mode-checked history query succeeded (true even for an empty database, null if monitoring could not run). `last_persisted_at` is the acquisition time of the latest stored cycle. `persistence_status` is operational for a recent stored cycle, stale for an old cycle, unavailable without evidence or following a newer observed write failure. `status` also requires a successful read. No probe writes to SQLite. |
| `mqtt` | `enabled` follows the publisher configuration (null if undetermined). `status` is disabled/reachable/unavailable. Reachable means a TCP connection to `broker` succeeded. `publisher_status` is disabled or unknown. Delivery requires independent subscriber evidence. |

Overall `ok` requires all five resource measurements, a running collector unit,
recent acquisition and persistence, and a disabled or reachable broker. Partial
evidence yields `degraded`; no resource metrics or a failed snapshot yields
`unavailable`. An expired cached snapshot reports `stale`.

| Environment setting | Default and use |
|---|---|
| `NATUREPATH_HEALTH_INTERVAL_SECONDS` | 10 seconds between API refreshes, per process. |
| `NATUREPATH_HEALTH_STALE_SECONDS` | Greater of 30 seconds or three refresh intervals. A cached snapshot older than this threshold is stale. |
| `NATUREPATH_COLLECTOR_STALE_SECONDS` | 30 seconds, inclusive maximum age for recent acquisition and persistence. Allow for the configured acquisition interval. |
| `NATUREPATH_COLLECTOR_UNIT` | Unset. NP-19 can supply the collector unit name to the API. Without it, process status is unavailable even during successful acquisition. |
| `NATUREPATH_COLLECTOR_HEARTBEAT` | Defaults to `<resolved-db-path>.<mode>.heartbeat.json`. Both processes must see the same local path and mode. A separate writable location helps diagnose database-directory failures. |
| MQTT endpoint | Use the [publisher settings](mqtt.md) in both processes. Only `NATUREPATH_MQTT_ENABLED=1` enables the probe. |

Intervals and thresholds must be positive finite seconds. Invalid health settings
log a warning and disable monitoring for that process. The collector uses the
persisted cycle as its normal evidence. On failed writes it records a small
atomic sidecar, throttled to the shorter of the health interval and half the
collector threshold, and records recovery once. No broker or systemd probes run
in acquisition. An unreadable sidecar can hide a write failure until stored
evidence ages out. Identity includes resolved database path and mode. Earlier
directory-wide heartbeat files are ignored.

On the Pi, compare two successive uncached snapshots to CPU tick deltas over
the same interval, thermal_zone0/temp, /proc/meminfo, filesystem usage and
/proc/uptime. Check broker loss and a controlled failed SQLite write during
acquisition and visitor feedback. NP-19 supplies service lifecycle and reboot
evidence. Capture the dashboard with hardware mode and timestamps visible.

The [PR #37 Raspberry Pi validation record](evidence/np-18/README.md) lists
the operator's observations and the two checks carried forward to NP-14.

## Recorded trail API for NP-21

All four routes use the same mode and error envelope as monitoring and accept no
query parameters. The five locations and distances are illustrative WGS84 map
configuration. Coverage counts logical points visited sequentially with one Pi.

| Request under `/api/v1/trail` | HTTP 200 response |
|---|---|
| `GET /points` | `{mode,points:[…]}` in increasing entrance-distance order. Each point has `point_id,label,latitude,longitude,distance_m,capture`. Capture is null or `{captured_at,sample,classification}`. The two NP-10 history objects retain their original fields. `captured_at` is the UTC time of operator confirmation (for example `2026-12-06T12:04:03+00:00`), or null for a legacy capture of unknown confirmation time. |
| `GET /summary` | Summary below, with `context: "recorded_demo"` on GET, capture and reset. Each first point is null or `{point_id,distance_m}`. Unknown counts missing captures. |
| `PUT /points/{point_id}/capture` | Send JSON with exactly one non-empty string `sample_id`. Creates or replaces this point, returning the summary from the same transaction. |
| `POST /reset` | Empty request body. Returns the empty summary even when already empty. |

An empty demonstration has five entries like this first element of `points`:

```json
{"point_id":"entrance","label":"Entrance","latitude":43.27,"longitude":-2.94,"distance_m":0,"capture":null}
```

With only a score-3 sample saved at the stream, the summary is:

```json
{
  "mode": "hardware", "context": "recorded_demo", "score": null, "state": "poor", "worst_known_score": 3,
  "recorded_count": 1, "total_count": 5,
  "distribution": {"good": 0, "caution": 0, "poor": 1, "unknown": 4},
  "first_poor": {"point_id": "stream", "distance_m": 310}, "first_caution": null,
  "first_unknown": {"point_id": "entrance", "distance_m": 0}
}
```

After reset, score and worst known score are null, state is unavailable, count
is zero, all five points are unknown, and the entrance is the first unknown.
For the complete rule see [the GTCI definition](trail-condition-index.md#recorded-global-trail-condition).

Use the live status and measurements routes to preview a point. Both may advance
between requests. Match `current.sample_id` and `measurements.sample_id` before
presenting them together. Keep the ID of the preview the operator actually
approved. This Bash example assumes the operator has observed stable readings
and selected the stream. Replace the illustrative ID with the approved one.

```bash
base=http://127.0.0.1:5000/api/v1
curl -fsS "$base/trail/points"
curl -fsS "$base/status"
curl -fsS "$base/measurements"
curl -sS -X PUT "$base/trail/points/stream/capture" -H 'Content-Type: application/json' \
  -d '{"sample_id":"4c8bd14a5cef4b8db5a8aaa4fc63e819"}'
curl -fsS "$base/trail/summary"
# Explicit operator reset
curl -fsS -X POST "$base/trail/reset"
```

A sample ID can occupy one point at a time. If another point holds it, capture
returns HTTP 409 with `sample_already_assigned`. This conflict takes precedence
over expiry. For the same point and ID, a retry within the original freshness
window returns 200 with the current summary and preserves the confirmation time.
A fresh explicit retry on a legacy capture with a null time records that
confirmation. An expired same-point retry returns `sample_expired` and preserves
the capture. Saving a different eligible ID updates `captured_at`. Replacement
or reset releases the former ID for another point if it is still eligible.

On rejection, keep the previous capture visible. A new preview needs a new
operator confirmation. An expired request returns HTTP 409, for example:

```json
{"mode":"hardware","error":{"code":"sample_expired","message":"Original classification deadline has passed"}}
```

| HTTP | Trail error codes |
|---|---|
| 400 | `invalid_query` for query parameters. `invalid_request` for missing, malformed or extra capture fields, a non-JSON capture or a reset body. |
| 404 | `point_not_found` for an unknown point. `sample_not_found` for an ID absent from this acquisition database, including a pruned ID. |
| 409 | `sample_already_assigned` for a sample held by another point. `sample_expired` after the inclusive original deadline. `sample_unavailable` for an unavailable classification. `invalid_sample` for a missing/malformed result, incompatible schema, algorithm or calibration mode, failed mandatory quality, inconsistent score/state or invalid timing. |
| 503 | `database_unavailable` for a missing, busy, inaccessible or incompatible database. |

### Demonstration workflow

Dev mode (`bash start-dev.sh`) represents a local station. The button presents
the current local LTCI. Demo mode (`bash start-demo.sh`) uses the same physical
station to represent one illustrative trail with five logical points.

**Operator.** Select a point in the backoffice, observe live measurements and
LTCI, and physically reproduce the selected point's conditions. Once readings
stabilise, explicitly confirm a fresh valid capture. Repeat for the other points
while preserving previous captures, then inspect the recorded GTCI. NP-23
provides the API for this workflow. The NP-21 backoffice implementation is tracked
separately, and the requests above support running the workflow directly.

**Visitor.** Approach the idle station and press the physical button. Demo mode
presents the recorded global trail condition and the relevant distance from the
entrance when available, with LED and buzzer feedback. Outputs automatically
return to idle after five seconds by default.

### Five-point Raspberry Pi reproduction procedure

See the [physical validation report](evidence/np-23/README.md) for the observed
results and limits of the 2026-12-06 run.

1. On the Pi run `bash start-demo.sh` (hardware, `data/demo.db`, collector
   `--feedback demo`). The development launcher selects live feedback. For a
   software rehearsal use the simulation commands above, adding `--feedback demo`
   to the collector. Keep the API on the same mode and database.
2. With the operator's agreement reset the demo and check the five null captures,
   the empty summary and the button's `Demo: UNAVAIL` and `0/5 recorded`.
3. Reproduce the conditions of Entrance, Meadow, Stream, Ridge and Lookout in
   turn at the single station. For each point, let the sensors stabilise, inspect
   matching live status and measurements, then explicitly PUT the selected ID.
   Record the setup, distinct sample ID, original sample time, `captured_at`,
   LTCI and returned summary. Include a poor and a caution setup where achievable.
   Check the first relevant distance from the entrance and the partial-state rule.
4. After five saves compare the GTCI with the maximum saved score. Change live
   conditions without saving and press the button after the old deadline. Check
   the recorded state and distance, mapped LED, button acknowledgement and short
   buzzer. The demo reader polls between acquisitions (250 ms between reads)
   outside the hardware lock. The 20 ms button worker renders the latest snapshot.
   During a consultation a failed read displays `Demo: UNAVAIL` / `Database error` until recovery.
5. Recapture the worst point with a fresh stable setup. Verify the replacement
   ID, recomputed summary and physical outputs. Restart both processes with the
   same database and check the saved IDs. Reset, press again and compare history
   before the next prune. Save responses and observed LCD, LED and buzzer behaviour
   with the revision. Prior NP-10 hardware evidence covers its original live flow.

## Verification

Run the software suite from the repository root. Process tests use an ephemeral
loopback port, temporary SQLite files and the simulation profile.

```bash
.venv/bin/python -m unittest discover -s tests -v
```

### Raspberry Pi acceptance procedure

The operator completed physical validation on 2026-12-02 at `36b706d`. All four
routes were queried on the Pi and a separate LAN computer retrieved status.
The [physical validation record](evidence/np-10/README.md) includes the observed
sensor values, original IDs and timestamps, restart results and actuator checks.
Use the following steps to reproduce the checks.

1. Use the prepared Pi environment and agreed wiring. Confirm that the calibration
   workbench and other collectors have released the devices using the
   [ownership preflight](acquisition.md#real-pi-check-and-three-minute-run).
   Use a stable, calibrated setup with the probe in soil. Start in the repository
   root in both Pi terminals. Use the same dedicated validation DB path throughout.
2. In terminal A run:
   ```bash
   export NATUREPATH_MODE=hardware NATUREPATH_DB_PATH=data/np10-pi-validation.db
   PYTHONPATH=src ~/grove_env/bin/python -m naturepath.collector --node-id naturepath-pi5 --interval 5 --profile data/calibration/hardware/profile.json
   ```
   Observe the idle outputs, then press the button to inspect the LCD/LED after a fresh
   classification. Note the UTC time, physical setup and any persistence errors.
3. In terminal B run:
   ```bash
   export NATUREPATH_MODE=hardware NATUREPATH_DB_PATH=data/np10-pi-validation.db
   hostname -I
   PYTHONPATH=src ~/grove_env/bin/python -m naturepath.api --host 0.0.0.0 --port 5000
   ```
4. In a third Pi terminal, use `base=http://127.0.0.1:5000/api/v1` and query
   status, measurements, a sensor and history using the curl examples above.
   For filtered history use `node=naturepath-pi5`. On another LAN device set
   `base=http://<Pi-LAN-IP>:5000/api/v1` using the printed address and run
   `curl -fsS "$base/status"`. Save the responses.
   Verify hardware mode, node, UTC timestamps, units, profile hash, quality and
   agreement between a valid current result and the physical indicator. If a
   mandatory input is unavailable, record its reason and obtain a fresh valid
   physical setup before testing classification expiry.
5. Stop A with Ctrl-C while B runs. Save the final latest sample ID and the
   classification. After its deadline check `curl -fsS "$base/status"` for
   unavailable, null score, stale=true and the same ID/timestamps in last_known.
6. Restart A with the same command. Verify unavailable on startup, then a new
   sample ID after acquisition. Run `curl -fsS "$base/history?limit=10"` and
   verify that the saved cycle still has its original ID, measurements, reasons
   and timestamps. Stop B for two acquisition intervals, restart B and verify
   that history includes the intervening cycles. Save HTTP outputs and operator
   observations with the code revision; stop both processes with Ctrl-C.
