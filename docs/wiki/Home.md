# NaturePath

NaturePath is an experimental Raspberry Pi 5 station for monitoring conditions
at a trail. It combines Grove readings, the local Trail Condition Index (LTCI),
SQLite history, a Flask monitoring interface and button-activated visitor
feedback. Optional MQTT publishes station cycles to a local broker.

The software and Raspberry Pi checks are implemented, but calibration remains
experimental. Results do not certify trail safety, accessibility or sensor
accuracy. This prototype uses one physical station; the five trail locations in
demo mode are illustrative points measured sequentially, not a sensor network.

## Guides

- [Architecture and design decisions](Architecture-and-Design)
- [Setup and operation](Setup-and-Operation)
- [Hardware and calibration](Hardware-and-Calibration)
- [API and integrations](API-and-Integrations)
- [Operations and troubleshooting](Operations-and-Troubleshooting)
- [Academic scope](Academic-Scope)
- [Evidence and limitations](Evidence-and-Limitations)

## Project links

- [Repository README](https://github.com/KevinSaurel/NaturePath#readme)
- [Repository documentation index](https://github.com/KevinSaurel/NaturePath/blob/main/docs/README.md)
- [GitHub Project](https://github.com/users/KevinSaurel/projects/2)
- [Issues and release planning](https://github.com/KevinSaurel/NaturePath/issues)

The Wiki is a concise guide. Detailed contracts, procedures and original
evidence remain in the canonical repository documentation linked from each page.
