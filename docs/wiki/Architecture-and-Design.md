# Architecture and design

```mermaid
flowchart LR
    Sensors["Grove sensors"] --> Collector["Collector"]
    Collector -->|Local sample| LTCI["Local classification · LTCI"]
    Collector -->|Measurements| DB[("SQLite")]
    LTCI -->|Classification| DB
    LTCI -->|Live condition| Feedback["Visitor feedback"]
    DB -->|Recorded points · GTCI in demo mode| Feedback
    Button["Visitor button"] --> Feedback
    Feedback --> Outputs["LCD · LED bar · buzzer"]
    Collector -->|Optional cycle telemetry| MQTT["Mosquitto broker"]
    DB <-->|Reads and trail capture writes| API["Flask REST API"]
    Weather["Open-Meteo"] -->|Ambient estimates when needed| API
    API <--> Dashboard["Operator backoffice"]
    MQTT --> Subscriber["MQTT subscribers"]
    Systemd["systemd (automatic mode)"] -. supervises .-> Collector
    Systemd -. supervises .-> API
    Systemd -. supervises .-> MQTT
```

The collector owns the hardware and passes each sample to the classifier. It
stores the measurements and their classification together in SQLite and drives
the visitor outputs. Flask reads persisted data and handles trail captures
independently of acquisition.
Open-Meteo supplies display context through the API. Local classification and
visitor feedback work independently of the weather provider and MQTT broker.
The collector and API run independently; the broker is not part of either Python process. For the acquisition flow, concurrency, frontend and all Python module responsibilities, see the [repository architecture](https://github.com/KevinSaurel/NaturePath/blob/main/docs/architecture/architecture.md).

## Local Trail Condition Index (LTCI)

LTCI v1.2 scores a single sample using three factors. The calibration profile
sets the raw soil and water boundaries and the accelerometer's level reference.

| Factor | Severity used in the score |
| --- | --- |
| Soil moisture (M) | Dry = 0, damp = 1, wet = 2 |
| Surface water (W) | Absent = 0, detected = 1 |
| Calibrated inclination (S) | Low = 0, moderate = 1, high = 2, very high = 3 |

The score is equivalent to **LTCI = min(4, S + max(M, 2 × W))**. The
implementation evaluates explicit rules and records the reasons that apply.
For example, wet soil on a low incline scores 2, while wet soil on a moderate
incline scores 3. Temperature and humidity provide context outside the score.

| Score | Condition |
| --- | --- |
| 0–1 | Good |
| 2 | Caution |
| 3–4 | Poor |
| No score | Unavailable when calibration or a required input is unusable, including stale data |

See the [classifier reference](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/trail-condition-index.md) for thresholds, data quality and the scoring rules.

## Global Trail Condition Index (GTCI)

The demonstration uses one station to capture valid local scores in sequence for
five illustrative trail points. Once all five points have a saved result, the
GTCI is the highest recorded LTCI and uses the same condition levels. Captures
retain their original timestamps and stay fixed as new live samples arrive.

With any point missing, the global score stays unset. The partial result is
`poor` if any recorded point is poor and `unavailable` otherwise. The summary
also reports the number of captured points and the worst known score. Conditions
between points remain unknown. See the [five-point procedure](https://github.com/KevinSaurel/NaturePath/blob/main/docs/reference/storage-api.md#five-point-raspberry-pi-reproduction-procedure).
