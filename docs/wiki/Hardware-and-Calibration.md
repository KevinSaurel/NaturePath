# Hardware and calibration

The following is the software-configured Grove Base HAT map. Port labels are
Grove connector labels, not Raspberry Pi header pin numbers.

| Module | Grove port | Signal or address |
| --- | --- | --- |
| Soil moisture | A0 | HAT ADC channel 0, ADC `0x08` |
| Water sensor | A2 | HAT ADC channel 2 |
| Temperature/humidity | D5 | BCM GPIO 5; reported DHT11 family |
| Buzzer | D16 | BCM GPIO 16 |
| Red LED button | D24 | LED BCM 24; active-low button BCM 25 |
| LED bar | D22 | Data BCM 22; clock BCM 23 |
| White-on-blue LCD | Any I2C socket | Bus 1; expected `0x3E` |
| ±1.5g accelerometer | Another I2C socket | Bus 1; expected `0x4C` |

The HAT ADC address was verified. The software map matches archived captures;
operator-reported Pi tests cover real readings and physical visitor outputs.
Those records are not an independent audit of each cable, board revision or
driver identity. Power off the Pi before moving Grove cables and check the
[complete wiring and output contract](https://github.com/KevinSaurel/NaturePath/blob/main/docs/architecture/hardware.md).

Eleven calibration batches (320 observations) are preserved in [NP-07 evidence](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-07/analysis.json).
The soil and water cutoffs are initial experimental references for that setup.
The angle references include visually estimated intermediate angles. There are
no independent between-day repeats or scientific accuracy claims. ADC counts
are not volumetric soil-water percentages.

See the [calibration report](https://github.com/KevinSaurel/NaturePath/blob/main/docs/evidence/np-07/calibration-results-2026-11-29.md)
for provenance, operator clarifications, original-file hashes and uncertainty;
see the [workbench guide](https://github.com/KevinSaurel/NaturePath/blob/main/docs/guides/calibration.md)
for safe operation and exports.