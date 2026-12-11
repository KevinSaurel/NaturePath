# Periodic acquisition and sample contract v1

Run from the repository root on the Pi with the existing project virtual environment.
Each line on stdout is one complete JSON object. Errors that terminate the process
go to stderr. There is no HTTP server or acquisition worker thread.
Run the command in its own process, which also bounds the lifetime of any
internal GPIO library threads.

```bash
export PYTHONPATH=src
.venv/bin/python -m naturepath.acquisition --simulate --node-id bench --interval 1
# Ctrl-C requests an orderly shutdown.
```

The default node is `naturepath-01`. The default interval is 5 seconds, configurable
from 0.001 to 86400 seconds. The range bounds scheduler precision and interruptible
waits. Actual throughput depends on the sensors. Omit `--simulate` for hardware.
An optional `--profile FILE` selects a level reference once at startup.
A missing driver or busy lock never switches the selected mode.

## Real Pi check and three-minute run

Check the wiring against [the hardware map](../architecture/hardware.md). Run the following in
Bash on the Pi. The preflight checks other users' open device handles, including
non-NaturePath programs. If any are listed, identify the owner and coordinate
shutdown before proceeding. Keep calibration and other Grove tools stopped
throughout the run. A preflight is a point-in-time check.

```bash
cd ~/NaturePath
(
  set -eu
  sudo -v
  test -c /dev/i2c-1
  pgrep -af '^([^ ]*/)?python[^ ]* -m naturepath\.(acquisition|calibration)' && exit 1
  if sudo fuser -v /dev/i2c-1 /dev/gpiochip* /dev/gpiomem*; then exit 1; fi
  run_dir=$(mktemp -d /tmp/naturepath-np08-pi-XXXXXX)
  echo "$run_dir"
  PYTHONPATH=src timeout --foreground --preserve-status --signal=TERM 180s \
    .venv/bin/python -m naturepath.acquisition --node-id naturepath-pi5 \
    --interval 5 --profile docs/evidence/np-07/profile.json \
    > "$run_dir/samples.jsonl" 2> "$run_dir/stderr.log"
  wc -l "$run_dir/samples.jsonl"
  cat "$run_dir/stderr.log"
  .venv/bin/python -c 'import collections,json,sys; rows=list(map(json.loads,open(sys.argv[1]))); print({k:dict(collections.Counter(r["sensors"][k]["quality"] for r in rows)) for k in rows[0]["sensors"]})' "$run_dir/samples.jsonl"
)
```

For an unbounded foreground run, omit `timeout` and its options. Ctrl-C or
`kill -TERM <collector-pid>` wakes the interruptible wait. An in-flight driver
call or synchronous consumer finishes before cleanup. The DHT adapter preserves
the caller's SIGTERM handler across lazy Blinka initialization. On this Pi, importing
Blinka's PulseIn otherwise installs a handler that exits with status 1, even
when using bitbang mode. A permanently hung kernel
or driver call has no application-level cancellation guarantee.

## Ownership and timing

`open_device()` acquires a nonblocking Linux `flock` before constructing
`Hardware`. Both the workbench and collector first lock
`/run/lock/naturepath-grove.lock` (shared across checkouts/data directories),
then the existing calibration directory's `.hardware.lock` for compatibility.
The collector uses `data/calibration` relative to the working directory.
Operators running older workbenches must stop those instances, particularly
when using a different data directory. All new owners must see the same system
lock inode and have read access to it and permission to create it on first use.
Never delete a lock file to release it. The kernel releases the lease when the
file descriptors close. Simulation bypasses both locks.

A single synchronous loop calls the existing device's `read()` under an
in-process reentrant lock. Each driver reports errors separately. Emission
happens outside the lock. The first poll is immediate. Monotonic deadlines
advance on the original grid and missed ticks are skipped. Wall time only
labels observations. Unexpected aggregate read, consumer or cleanup exceptions
terminate the CLI with exit code 1. The device attempts DHT exit, claimed GPIO
cleanup and I2C close before releasing either lease, even on errors.

## JSON v1

[Five complete examples](../examples/acquisition-v1.json) cover a real snapshot,
simulation, invalid/missing sensors, a stale cached reading and an actual DHT
failure from the first hardware run. The example
file wraps them in a descriptive map. Each value has the exact CLI wire shape.
The simulation examples are fixtures. [Real Pi JSON Lines](../evidence/np-08/pi-run.jsonl)
contains the original line-oriented output from the corrected 180-second run
on 29 November 2026, 22:24:27–22:27:22 UTC. All 36 snapshots used the #7
profile. Every channel was fresh in all snapshots except the DHT, with 34
fresh readings and two isolated checksum errors. Soil stayed at 0 ADC counts,
water ranged from 2564 to 2720 counts and the button remained unpressed.
These are observations without a controlled stimulus. SIGTERM exited 0 with
empty stderr. The lease could be reacquired immediately after shutdown.

| Top-level field | Meaning |
|---|---|
| `schema_version` | Integer 1. Reject unsupported major versions. |
| `node_id`, `mode` | Nonblank node name and either `hardware` or `simulation`. |
| `timestamp` | UTC ISO 8601 with offset, after the sensor poll. |
| `sensors` | Object containing all five named entries, even on failure. |
| `level_reference` | Status, nullable source capture ID, nullable vector in g, nullable error. |
| `calibrated_tilt_deg` | Unsigned angle against the selected level vector, or null. Inherits accelerometer freshness. |

| Sensor key | Fields in `values` and corresponding `units` |
|---|---|
| `moisture`, `water` | `raw` (ADC count), `millivolts` (mV). Zero can be a successful observation. |
| `environment` | `temperature_c` (°C), `humidity_pct` (%RH). |
| `accelerometer` | `x_g`, `y_g`, `z_g` (g), `tilt_deg` (deg from the driver's original +Z reference). |
| `button` | `pressed` (boolean), sampled level at observation time. |

Each sensor includes a fixed-key `values` object with numbers, a boolean for
the button, or JSON null for unavailable fields. `units` maps the same keys
to strings. `measured_at` is the UTC time of the observation, null when unknown.
`age_s` is sample time minus observation time, null if unknown. `cached` marks
driver cache reuse. A DHT cache hit retains its original timestamp. Other
hardware channels are stamped when their individual reads return. A failure
does not carry forward a previous success.

| `quality` | `valid` | Interpretation |
|---|---|---|
| `fresh` | true | Successful, usable observation within its age limit. |
| `stale` | false | Successful observation exceeds its limit. Original values and time remain visible. |
| `invalid` | false | Driver error, malformed value or timestamp, or a future observation time. |
| `missing` | false | No sensor record was returned. |

`error` is null for fresh observations or a diagnostic string otherwise.
`max_age_s` is inclusive and allows two expected poll periods. For ADC, button
and accelerometer it is twice the collector interval (the accelerometer's
32 Hz internal update rate is faster than the default polling rate). For
environment it is twice the larger of the interval and the DHT driver's
3-second minimum between attempts. At a 1-second collector interval these
limits are 2 and 6 seconds respectively. At 5 seconds both are 10 seconds.
The same limits apply to simulation. The flags describe publication time.
Consumers serving a saved snapshot must also check its age against current UTC
using the original `measured_at`; never reset freshness on retrieval.

The operator observed that the soil probe reads 0 ADC counts in air with no
soil contact. Acquisition preserves a successful zero reading. The raw count
alone cannot establish probe contact or soil condition. Interpretation of
values outside the calibrated ranges belongs to #9.

## Level reference and downstream contracts

Pass the #7 profile explicitly on the same mounting and wiring used to capture
it. The loader checks mode and wiring, three finite components, the workbench's
0.8 < magnitude < 1.2 g criterion and a nonempty source capture ID. Only an
`applied` reference produces a calibrated angle. Missing/unselected profiles
yield `missing`, different mode/wiring yields `incompatible`, malformed,
unreadable or incomplete profiles yield `invalid`. All allow raw collection.
Original axes and driver tilt remain available. The calibrated angle uses the
existing dot-product helper. There is no soil/water threshold application or
mounting verification in software.

- **#9** consumes the snapshot through the
  [experimental LTCI classifier](trail-condition-index.md). Give it the trusted
  collector interval so it can verify mandatory `max_age_s` declarations,
  recompute calibrated tilt and report the earliest expiry. Keep each run's
  collector configuration and exact profile alongside the samples. Acquisition
  v1 includes level-reference details but no analog profile hash or analog
  capture IDs. Acquisition assigns no trail class.
- **#10** can pass a synchronous storage callback as `emit` to `collect`.
  Persist the snapshot with mode, units, timestamps and reference provenance.
  API readers consume persisted samples without opening hardware.
- **#11** can use the example objects through #10. Show quality and simulation
  mode, including when history has aged since publication.
- **#12** can use `with open_device() as (device, io_lock)`, instantiate PR #24's
  `VisitorFeedbackController(device, lock=io_lock)`, and start its independent
  fast button polling. Call `collect(device, io_lock, stop, emit, ...)` inside
  this scope. The controller receives the absolute LTCI deadline as described in
  [the classifier integration](trail-condition-index.md#np-12-integration). Stop the controller in
  a `finally` block and ensure its worker exits before leaving the device
  context. Do not hold the I/O lock while
  joining. Whole sensor polls serialize access, so a slow DHT read can delay
  button polling. Verify latency on the Pi when integrating #12. The telemetry
  button field cannot reconstruct short press events.

Run all automated checks with
`PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v`.

## Local visitor feedback (NP-12)

Enable the integrated collector, LTCI and physical feedback on a single shared
hardware instance (stop the calibration workbench and other collectors first):

```bash
PYTHONPATH=src .venv/bin/python -m naturepath.acquisition \
  --visitor-feedback --node-id naturepath-pi5 --interval 5 \
  --profile docs/evidence/np-07/profile.json
```

The controller receives the classifier's absolute UTC `valid_until`; it checks
expiry without waiting for the next sample. The button polling worker uses the
same reentrant I/O lock, and is stopped before the device/lease is released.
JSON output remains acquisition v1. `--simulate` is explicit and the real
calibration profile is not a simulation profile; do not treat simulated readings
as valid real LTCI. Physical feedback was verified on the Raspberry Pi. See [NP-12 evidence](../evidence/np-12/validation.md).
