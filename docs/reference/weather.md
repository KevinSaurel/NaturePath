# Environmental fallback

The dashboard reads `GET /api/v1/environment` alongside the existing raw sensor
and classification endpoints. Each field uses its fresh DHT11 value first. Only
an unmet field can use an outdoor model estimate. The response carries the
station mode so simulation remains identifiable.

## Station configuration

Set `NATUREPATH_LATITUDE` and `NATUREPATH_LONGITUDE` in the **API process**
environment before starting the API or either launcher. Use the actual monitored
location in decimal degrees. Missing or invalid settings leave local service
available with weather unconfigured. No provider key is needed. Under systemd, set these values in `deploy/naturepath.env` (or an operator-managed API environment override) and restart `naturepath-api`. The default deployment does not ship station coordinates. For manual execution, export them before starting the API or launcher.

| Setting | Default | Supported values |
| --- | --- | --- |
| `NATUREPATH_LATITUDE`, `NATUREPATH_LONGITUDE` | unset | −90…90, −180…180 |
| `NATUREPATH_WEATHER_REFRESH_S` | 900 | integer, 1…86400 seconds |
| `NATUREPATH_WEATHER_TIMEOUT_S` | 3 | positive socket timeout up to 30 seconds |

On a fallback request, one background thread per API process at most retrieves
both current fields. The first read can report `pending`; the next dashboard poll
picks up the result. The cache expires at the **provider observation time** plus
the configured interval. Set the interval with the provider's 15-minute model
step in mind. A timeout, malformed response or expired observation triggers
retry on subsequent demand after 5, 10, 20… seconds, capped at 300 seconds or
the refresh interval, whichever is shorter. Recovery stops new requests as soon
as both local readings are usable. A request already in flight can finish.
Restarting the API clears its in-memory cache. Each WSGI process has its own cache.

## REST contract for the dashboard, analytics and OpenAPI

A successful read returns HTTP 200 with `mode`, `sample_id`, `local_quality`,
`local_error`, `weather_status` and `measurements`. Each of `temperature_c` and
`humidity_pct` has a numeric or null `value`, `unit` (°C or %RH), `source`
(`local`, `open_meteo`, `unavailable`), UTC `observed_at`, `fresh` and
`fallback`. An unavailable field has null value/time and both flags false.
`weather_status` reports `not_needed`, `unconfigured`, `pending`, `available`
or `failed`. A partial provider response can leave a field unavailable.
Provider availability is separate from sensor quality. Query parameters return
400, an initialized empty database returns 404, and database failure returns 503.

Local age uses the original observation time and acquisition maximum age.
A partial DHT pair retains the good sibling and reports aggregate quality
`invalid` and the error. A driver exception without a usable pair invalidates
both fields. The raw measurements and history routes retain sensor provenance.
Recent analytics (#18) can use history for measured data; estimates exist only
in the current effective response. LTCI, recorded points, GTCI and visitor feedback
consume the original local contracts. Use this endpoint and its
[fixture API responses](../evidence/np-16/simulated-api.json) for #15 OpenAPI.

The response examples came from the Flask test client with a temporary SQLite
database, a fixed simulation clock and a fixture weather provider. Reproduce
the scenarios with `.venv/bin/python -m unittest discover -s tests -p test_weather.py`.
The dashboard labels estimates with an explicit warning and credits the
[Open-Meteo current weather service](https://open-meteo.com/en/docs#current).

## Raspberry Pi validation

On 9 December 2026 the operator confirmed fallback and recovery during a controlled
DHT11 failure. The [Pi validation report](../evidence/np-16/README.md) records both
sources and their values, continuity of visitor feedback, and the 113-test result.
The network outage scenario in step 4 has automated coverage only.

### Repeating the demonstration

1. Stop other hardware collectors. In two shells, use the station environment,
   export `PYTHONPATH=src`, `NATUREPATH_MODE=hardware` and the same new evidence
   database path in `NATUREPATH_DB_PATH`. Set the coordinates in the API shell.
2. Run `~/grove_env/bin/python -m naturepath.api` in the API shell. In the
   collector shell, use this temporary failure injection. It affects only DHT
   reads during the specified window and ends on Ctrl-C.

   ```bash
   ~/grove_env/bin/python - <<'PY'
   import time
   from unittest.mock import patch
   from naturepath.collector import main
   from naturepath.hardware import Hardware

   original = Hardware._environment
   started = time.monotonic()
   def read_environment(device):
       if 30 <= time.monotonic() - started < 90:
           raise RuntimeError('NP-16 controlled DHT failure')
       return original(device)

   with patch.object(Hardware, '_environment', read_environment):
       raise SystemExit(main([]))
   PY
   ```

3. Open the dashboard and record `/api/v1/environment` and
   `/api/v1/measurements/environment` before, during and after injection. Check
   the sample IDs, observation times, warning and automatic recovery. Inspect
   `/api/v1/status`, `/api/v1/history` and the physical button feedback in all
   three phases. Keep the Grove modules connected.
4. Repeat with Internet access unavailable to the API while loopback remains
   reachable. Restart the API to clear the cache for a cold failure. Record
   unavailable fields, ongoing sample timestamps and physical feedback. Record actual evidence if repeating this optional scenario; NP-16 is closed.
