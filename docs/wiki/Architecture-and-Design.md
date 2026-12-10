# Architecture and design

NaturePath is a single-station application with separate collection and serving
processes:

```text
Grove sensors -> hardware adapter -> collector -> LTCI -> SQLite
                       |              |                    |
                       +-> visitor outputs                 +-> Flask API/dashboard
                                      +-> optional MQTT
```

The collector is the only station process that owns GPIO/I2C. A process-wide
hardware lease prevents another collector or the calibration tool from opening
the same devices. Flask reads persisted samples rather than reading hardware for
each request. SQLite records the source mode so simulation cannot be mistaken
for hardware data.

LTCI is a versioned experimental classifier. It preserves sensor quality,
timestamps, profile identity and reason codes. Open-Meteo is a per-field fallback
for missing local ambient values; it does not rewrite sensor history or affect
LTCI. Optional MQTT is best-effort and does not stop acquisition or physical
feedback when the broker is unavailable.

The five-point trail demo uses one station at five logical points in sequence.
Its coordinates and distances are illustrative and do not imply continuous route
coverage. The monitoring dashboard is implemented; the trail-map/capture
backoffice is tracked separately in [issue #21](https://github.com/KevinSaurel/NaturePath/issues/21).
Automatic boot setup and a committed `systemd` unit are pending. The [station OpenAPI specification](https://github.com/KevinSaurel/NaturePath/blob/main/openapi.yaml) covers the REST interface.

For module ownership and implementation boundaries, see the canonical
[architecture reference](https://github.com/KevinSaurel/NaturePath/blob/main/docs/architecture/architecture.md).