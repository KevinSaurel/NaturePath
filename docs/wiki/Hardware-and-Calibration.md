# Hardware and calibration

The Raspberry Pi 5 reads sensors and drives visitor outputs through a Grove
Base HAT. The table uses Grove connector labels and BCM GPIO numbers.

| Module | Grove port | Signal or address | Purpose |
| --- | --- | --- | --- |
| Soil moisture | A0 | HAT ADC channel 0, ADC `0x08` | Distinguishes dry, damp and wet soil at the probe. |
| Water sensor | A2 | HAT ADC channel 2 | Detects surface water at the sensor. |
| Temperature/humidity | D5 | BCM GPIO 5; reported DHT11 family | Measures local air temperature and relative humidity. |
| Buzzer | D16 | BCM GPIO 16 | Signals the condition with a short sound pattern. |
| Red LED button | D24 | LED BCM 24; active-low button BCM 25 | Requests a condition update and acknowledges the press. |
| LED bar | D22 | Data BCM 22; clock BCM 23 | Shows a distinct pattern for each condition. |
| White-on-blue LCD | Any I2C socket | Bus 1; expected `0x3E` | Shows the condition in text and provides a brief explanation. |
| ±1.5g accelerometer | Another I2C socket | Bus 1; expected `0x4C` | Estimates inclination relative to a level reference when fixed to the monitored surface. |

Power off the Pi before moving Grove cables. See the [hardware reference](https://github.com/KevinSaurel/NaturePath/blob/main/docs/architecture/hardware.md).

## How calibration works

The workbench records labelled batches for dry, damp and wet soil, and for dry
and wet water-sensor conditions. The experimental cutoffs are placed midway
between adjacent, non-overlapping raw ADC ranges. The average acceleration
vector in the level batch provides the zero reference for inclination. The
workbench exports the readings and profile so that a classification can be
traced to its references.

The recorded session contains eleven batches and 320 observations. ADC counts
indicate relative sensor response under the recorded setup. See the [calibration
report](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-07/calibration-results-2026-11-29.md) and the [workbench guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/guides/calibration.md).
