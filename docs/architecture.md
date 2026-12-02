# Arquitectura prevista

```text
Humedad Grove → adaptador de hardware → adquisición periódica
                                            ↓
                                     índice experimental
                                      ↙            ↘
                          LCD / LED / buzzer       SQLite
                              ↑                     ↓
                            botón              Flask REST
                                                    ↓
                                                dashboard
```

## Separación propuesta

- `sensors`: lectura Grove, validación, unidades y errores de hardware.
- `classification`: reglas puras, umbrales configurables y estado `unavailable`.
- `indicators`: LCD, LED, buzzer y botón; definir los pines tras verificar cableado.
- `storage`: SQLite, lecturas UTC y consultas históricas.
- `collector`: único propietario de la adquisición e indicadores.
- `api`: Flask consulta el último estado persistido y el historial.

Esto es un diseño, no módulos implementados. Evitar que cada petición HTTP lea el
hardware y que el reloader de Flask arranque dos bucles de adquisición.
Los datos antiguos deben marcarse como no disponibles; definir el tiempo máximo de
validez al fijar la frecuencia de muestreo. Un modo simulado deberá identificarse
explícitamente, sin sustituir silenciosamente fallos del hardware.

## Rutas propuestas por el documento

| Ruta GET | Información |
| --- | --- |
| `/api/moisture` | Humedad del suelo |
| `/api/water` | Agua acumulada, opcional |
| `/api/environment` | Temperatura y humedad ambiental, opcional |
| `/api/inclination` | Inclinación, opcional |
| `/api/status` | Clasificación del sendero |
| `/api/all` | Todas las mediciones disponibles |

El JSON de ejemplo del PDF contiene `node_id`, `soil_moisture`, `status` y `timestamp`.
Antes de implementar, concretar esquema, unidades, información de errores y códigos HTTP.
The table above records the original proposal. The implemented monitoring routes,
SQLite model and process boundaries are in the [station guide](storage-api.md).

## Implemented acquisition layer

The standalone collector, versioned telemetry contract, hardware lease and downstream
integration points are documented in [Periodic acquisition](acquisition.md).

## Experimental local classification

`naturepath.classification` evaluates acquisition v1 samples with an explicit
evaluation time and calibration profile. It produces a versioned result with
a node ID, mandatory-factor severity, reasons, ambient context and the earliest
mandatory observation expiry. Persistence, the dashboard and visitor feedback
can consume this result without opening the hardware. The feedback controller
needs to enforce that deadline independently of the acquisition loop.
See the [LTCI specification and integration example](trail-condition-index.md).
