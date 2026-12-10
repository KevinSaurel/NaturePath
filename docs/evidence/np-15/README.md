# NP-15 station REST contract validation

Validated on Linux on 10 December 2026 against `0770994`, the merge of PR #37.
The [OpenAPI document](../../../openapi.yaml) describes the station application.
The [contract check](../../../scripts/validate_openapi.py) creates a temporary
simulation database, drives the actual Flask routes and compares their JSON
with the schema for the operation and returned status. It supplies a fixed UTC
clock, deterministic simulated readings and a fixture weather lookup. The health monitor reads fixed OS probe inputs for the warm-up example. An
invalid thermal reading and an injected monitor failure exercise unavailable
metrics and services. These checks exercise software
behavior and provide no new Raspberry Pi or live weather-provider evidence.

## Reproduce

From the repository root in a development virtual environment, run the following
commands. The MQTT integration test requires Mosquitto and mosquitto_sub on PATH
and permission to open loopback sockets.

```bash
python -m pip install -e '.[mqtt]' -r requirements-contract.txt
python -m openapi_spec_validator openapi.yaml
python scripts/validate_openapi.py
python -m unittest discover -s tests -v
git diff --check
```

The check compares method/path pairs from Flask's URL map in both directions.
It excludes the dashboard, static file handler and automatic HEAD/OPTIONS.
The calibration workbench runs as a separate application. Payload validation
uses JSON Schema Draft 2020-12 with format checks and resolves internal references
from the document root. Response examples are also compared for exact JSON equality
against the exercised responses. Every operation must have a linked HTTP 200
example reproduced by that operation. The capture request uses the published
JSON body.

| Check | Observed result |
| --- | --- |
| openapi-spec-validator 0.7.2 | `openapi.yaml: OK` for OpenAPI 3.1.2 |
| Route map | All 11 operations matched and each returned a schema-valid success |
| jsonschema 4.26.0, PyYAML 6.0.4 | 72 Flask responses validated, examples matched for all 38 operation/status pairs |
| Negative controls, in memory | An added undocumented route failed coverage. A score maximum changed to zero rejected an actual scored response. |
| Existing unittest suite | 126 passed during the earlier specification revision; not rerun after the final documentation simplification. The broker was supplied on the test process PATH. |
| Whitespace | Clean for tracked changes and new files |

## Final reference

The final specification contains 667 lines and documents all eleven
REST operations with concise descriptions, reusable schemas, successful
response examples and relevant error responses.

Internal business rules remain in the backend and technical documentation.
The final local validation confirmed OpenAPI 3.1.2 compliance, complete
route coverage, 72 schema-valid Flask responses and matching examples
for all 38 operation/status pairs.

The previous revision validated 55 responses and 16 named examples.

## Exercised behavior

| Operation group | Observations |
| --- | --- |
| Station | Empty latest reads returned 404. All five sensor reads succeeded. A missing water observation retained null values and quality `missing`. After the deadline, status moved the original classification to `last_known` and the live sensor reported `stale_now`. A fresh but unscored cycle kept its reasons in `current`. |
| Environment | A fresh pair used local readings. A partial DHT pair kept its local temperature and used an attributed Open-Meteo fixture estimate for humidity. |
| Analytics | History returned empty and filtered complete cycles. Recent windows returned empty, partial and full results. Invalid limits, duplicate parameters, blank filters and unknown parameters returned 400. |
| System | First CPU observation had null utilisation. The thermal metric omitted its numeric value on read failure. A failed monitor still returned 200 with nullable timing and SQLite readability. |
| Trail | Exercised zero, one and five recorded points, capture replacement, readback of the new ID, a full GTCI and reset. Nonempty reset body and blank ID returned 400. Unknown samples and points returned 404. Conflicts covered prior assignment, expiry, unavailable LTCI and incompatible algorithm metadata. |
| Errors | Missing database returned 503. An unmatched route and an unsupported method returned the Flask JSON error envelope (404 and 405). |

Three additional requests used curl over a loopback-only WSGI server with a
fresh temporary simulation database and a single fixture cycle. The archived
[HTTP status codes and complete JSON bodies](curl-responses.json) also passed
their response schemas. To repeat against a running simulation station, set
`BASE` to its local origin.

```bash
curl -sS -w '\n%{http_code}\n' "$BASE/api/v1/measurements/water"
curl -sS -w '\n%{http_code}\n' "$BASE/api/v1/trail/summary"
curl -sS -w '\n%{http_code}\n' "$BASE/api/v1/history?limit=501"
```

## Interpretation and review

The capture handler checks for a nonblank ID before lookup. An unknown
well-formed request can therefore return 404 even when its ID has no UUID
syntax. History accepts timezone-aware inputs supported by Python
`datetime.fromisoformat`, including offsets other than UTC. Emitted cycle
timestamps are UTC. Neither query-parameter uniqueness nor equality between
IDs in separate responses can be expressed by a single response schema.

Issue #15 remains open, P1 and In Progress in Sprint 3. Its listed dependencies
#10 and #29 are closed. Review and publication require a subsequent authorized
commit and PR. The Wiki links are changes to repository source pages.
