# NP-10 physical validation on Raspberry Pi 5

On 2026-12-02 the operator verified the path from physical sensors through LTCI
classification and SQLite persistence to REST API v1 and visitor feedback.
The tested revision was `36b706d` on `feat/np-10-persistence-api`.

| Setting | Tested value |
|---|---|
| Device and runtime | Raspberry Pi 5, Python 3.13.5, physical sensors and actuators connected |
| Acquisition | `hardware`, node `naturepath-pi5`, 5-second interval |
| SQLite file on the Pi | `data/np10-pi-validation.db` |
| Calibration profile on the Pi | `data/calibration/hardware/profile.json` |

## Physical measurements and local API

The operator queried all four GET routes locally on the Pi: `/api/v1/status`,
`/api/v1/measurements`, `/api/v1/measurements/{sensor}` and `/api/v1/history`.
The observed readings included 19.3 °C air temperature, 46% relative humidity,
soil moisture at 1824 ADC counts, surface water at 3255 ADC counts and a
calibrated inclination of approximately 2.52°. The reported hardware
classification was `good` with LTCI score 1. The operator supplied these values
without a sample ID associating them with a particular cycle below.

## Collector stop, expiry and restart

With the collector stopped, the API continued to respond. The operator supplied
the following selected status fields after the classification expired.

```json
{
  "state": "unavailable",
  "score": null,
  "stale": true,
  "current": null,
  "last_known": {
    "sample_id": "3b49463b64cf4155ae2bf42283f2c341",
    "state": "good",
    "score": 1,
    "sample_timestamp": "2026-12-02T12:12:33.739438+00:00",
    "valid_until": "2026-12-02T12:12:43.368115+00:00"
  }
}
```

After restarting the collector against the same database, the operator reported
this summary of the new current result.

```json
{
  "state": "good",
  "score": 1,
  "stale": false,
  "sample_id": "f3e47094213e44469f8902ab5146e059"
}
```

The operator also found the pre-restart ID `3b49463b64cf4155ae2bf42283f2c341`
in history at its original timestamp, `2026-12-02T12:12:33.739438+00:00`.
The IDs distinguish recovery of the previous record from acquisition of a new one.

## Acquisition while the API was stopped

After restarting the API, the operator retrieved ten consecutive persisted
samples with distinct IDs. The supplied timestamps are listed chronologically.

| Sample | UTC on 2026-12-02 |
|---:|---|
| 1 | 12:19:11.848087 |
| 2 | 12:19:16.847620 |
| 3 | 12:19:21.847651 |
| 4 | 12:19:26.848081 |
| 5 | 12:19:31.847598 |
| 6 | 12:19:36.847632 |
| 7 | 12:19:41.847600 |
| 8 | 12:19:46.848081 |
| 9 | 12:19:51.847604 |
| 10 | 12:19:56.847668 |

The nine gaps calculated from these timestamps range from 4.999517 to 5.000481
seconds. The operator observed continuous acquisition during the tested API
interruption. The individual IDs for this sequence and the exact API stop/start
times were not supplied.

## LAN access and physical feedback

From a separate development computer on the same LAN, the operator queried
`GET /api/v1/status` and supplied the following selected fields. Remote coverage
was limited to this route.

```json
{
  "state": "good",
  "score": 1,
  "stale": false,
  "mode": "hardware"
}
```

The operator observed the unavailable indication during collector startup and
the appropriate physical feedback after a valid classification arrived.
Alternating very wet soil with less humid soil changed both classification and
feedback. Varying device inclination also changed both. These qualitative
observations verify integration under the tested conditions. They do not
establish threshold accuracy or trail safety or accessibility.

## Automated checks and provenance

| Source | Evidence |
|---|---|
| Operator, Raspberry Pi 5 | All 94 automated tests passed on the Pi. The API excerpts, readings, times and manual observations above were supplied by the operator. Full terminal logs, photographs and video were unavailable for this report. |
| Direct SQLite extraction | The validation file was absent from the development checkout. No records were independently extracted from it. The persistence evidence above comes from the operator's REST history queries. |
| Documentation check, development computer | Codex independently ran `.venv/bin/python -m unittest discover -s tests -q` at revision `36b706d`. All 94 tests passed in 2.215 seconds using simulation and temporary test databases. |

## Issue #10 acceptance review

| Issue criterion | Evidence and extent of verification |
|---|---|
| SQLite retains readings and condition across restart | The Pi returned the previous sample ID and timestamp in history and a new current result after restart. Automated tests compare complete stored sample/classification pairs and exercise process restarts. |
| Current, all-measurement, sensor-specific and bounded history JSON routes | The operator queried all four on the Pi. Automated API tests verify their contracts and enforce the history response limit. |
| Explicit missing/stale values and API independent of GPIO | The Pi served an expired result as `last_known` with null current/score. Automated tests cover missing and invalid readings and expired unavailable cycles. The API reads SQLite; both process stop/restart directions were exercised on the Pi. |
| Persistent, ordered and filterable bounded history | The operator retrieved pre-restart and consecutive hardware samples. Automated tests cover deterministic ordering, ties, date/node/sensor/condition filters and limits. |
| Consistent JSON, error responses and LAN consumption | Automated tests cover empty or inaccessible databases, invalid queries and missing sensors. A second device received hardware status over the LAN. |

The implementation is committed and published. For the Definition of Done,
commit this evidence, reference #10 and link the report in the PR, confirm the
issue checklist against it, and obtain PR review and merge before closing #10.
The issue remains open. See the [storage and API tests](../../../tests/test_storage_api.py),
[process tests](../../../tests/test_station_processes.py) and
[station guide with curl examples and reproduction steps](../../reference/storage-api.md).
