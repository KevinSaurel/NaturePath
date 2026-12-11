# API and integrations

Flask serves the interactive operator backoffice at `/` and eleven JSON operations under
`/api/v1`. Sample and history reads use persisted data. Trail writes associate
an existing sample with a demonstration point or clear the recorded trail.

| Operation | Purpose |
| --- | --- |
| `GET /api/v1/status` | Current LTCI, or the last-known result when it has expired |
| `GET /api/v1/measurements` | Latest persisted acquisition sample |
| `GET /api/v1/measurements/{sensor}` | One sensor record from the latest sample |
| `GET /api/v1/environment` | Current temperature and humidity with per-field source information |
| `GET /api/v1/history` | Filtered persisted samples and classifications |
| `GET /api/v1/analytics` | Statistics over recent persisted samples |
| `GET /api/v1/system/health` | Raspberry Pi resources and component status |
| `GET /api/v1/trail/points` | Five configured demonstration points and their captures |
| `GET /api/v1/trail/summary` | Recorded GTCI, point coverage and worst known score |
| `PUT /api/v1/trail/points/{point_id}/capture` | Save or replace a point's capture using a valid sample ID |
| `POST /api/v1/trail/reset` | Clear point associations while retaining sensor history |

## Swagger UI

With Flask running, open `http://localhost:5000/docs` to browse the contract and
try GET requests (write operations are documented but intentionally not executable through Swagger UI). The browser needs Internet access to load Swagger UI assets.
The YAML is served at `/openapi.yaml`. See the [OpenAPI specification](https://github.com/KevinSaurel/NaturePath/blob/main/openapi.yaml)
for schemas, parameters, responses and examples, and the [station reference](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/storage-api.md#json-contract)
for operational details.

## MQTT and Open-Meteo

- **MQTT** lets subscribers receive station cycles independently of Flask.
  The opt-in collector publisher sends measurements and classifications as JSON
  to `naturepath/v1/cycles` by default. Delivery is best-effort, so messages may
  be skipped or redelivered during network failures. See the [MQTT guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/guides/mqtt.md).
- **Open-Meteo** provides attributed outdoor model estimates when a fresh local
  temperature or humidity value is unavailable and station coordinates are
  configured. The API caches estimates and uses them only for the current
  environment response. Stored sensor history and trail scores retain their
  local data. See the [weather reference](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/weather.md).
