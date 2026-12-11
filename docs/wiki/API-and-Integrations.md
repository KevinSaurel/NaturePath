# API and integrations

The Flask API serves the monitoring dashboard at `/` and versioned JSON routes
under `/api/v1`. The collector persists measurements; API requests do not start
sensor reads.

| Route | Purpose |
| --- | --- |
| `GET /api/v1/status` | Current or expired LTCI result and last-known value |
| `GET /api/v1/measurements` | Latest complete acquisition sample |
| `GET /api/v1/measurements/{sensor}` | One sensor from the latest sample |
| `GET /api/v1/environment` | Effective local/Open-Meteo temperature and humidity |
| `GET /api/v1/history` | Filtered persisted samples and classifications |
| `GET /api/v1/trail/points` | Five configured logical demo points and captures |
| `GET /api/v1/trail/summary` | Backend-computed recorded trail condition |
| `PUT /api/v1/trail/points/{point_id}/capture` | Save or replace a confirmed sample |
| `POST /api/v1/trail/reset` | Clear demo point associations, retain sensor history |

The [station reference](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/storage-api.md#json-contract)
defines schemas, filters, freshness, units, errors and examples. The
[weather reference](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/weather.md)
documents source and fallback fields. See the [station OpenAPI specification](https://github.com/KevinSaurel/NaturePath/blob/main/openapi.yaml) for all released operations.

MQTT is opt-in. The collector publishes JSON cycles to `naturepath/v1/cycles`
by default. Delivery is best-effort; samples may be skipped or redelivered during
network failure. See the [MQTT guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/guides/mqtt.md)
for settings and subscriber examples.