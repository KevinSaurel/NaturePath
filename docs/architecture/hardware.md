# Hardware inventory and validation

Inventory and printed board names were reported by the user on 12 November 2026.
Later calibration and Raspberry Pi evidence records real sensor/actuator use, but
does not independently identify every chip revision or re-audit every cable. The
configured map below is the software assignment; see the linked reports for the
scope of each operator-confirmed physical check.

## Raspberry Pi environment

- Raspberry Pi 5 Model B Rev 1.0, aarch64, Python 3.13.5.
- Existing `~/grove_env`: Grove setup, Flask 3.1.3 and smbus2.
- Existing lab code in `~/lab4`, `~/lab5` and `~/grove.py` is preserved.
- The Lab 4 setup checker passed on 12 November 2026: Pi 5 GPIO backend available,
  Grove HAT ADC at `0x08`, installed Grove ADC default matching `0x08`.
- Earlier missing device nodes were a restriction of the initial isolated session,
  not evidence of a disabled host I2C bus.

## Available modules

| Module as reported | Role in NaturePath | Expected interface / driver direction | Physical validation |
| --- | --- | --- | --- |
| Grove 16x2 LCD (White on Blue) v2.0 | Current condition and short explanations | I2C, expected family address `0x3E` | Operator confirmed text output on the Pi; character rows blank at idle, but the backlight may remain on. Exact revision/address was not independently audited. See [NP-23](../evidence/np-23/README.md). |
| Grove Temperature and Humidity Sensor v1.2 | Ambient measurements | Reported family matches DHT11; digital timing protocol | Operator confirmed real readings, controlled failure and recovery on the Pi. See [NP-16](../evidence/np-16/README.md). Exact sensor identity remains as reported. |
| Grove Buzzer v1.2 | Brief acoustic feedback | Digital output with bounded pulses | Operator confirmed physical visitor feedback on the Pi. See [NP-23](../evidence/np-23/README.md). |
| Grove Red LED Button v1.0 | Request information and acknowledgement LED | LED on slot GPIO; active-low button on `pin + 1` | Button consultation and integrated LED were operator-confirmed on the Pi. See [NP-23](../evidence/np-23/README.md). |
| Grove Moisture Sensor v1.4 | Ground moisture input | Analog via HAT ADC | Eleven archived batches include soil references; the operator confirmed a zero reading with the probe in air. Thresholds remain setup-specific and experimental. See [calibration evidence](../evidence/np-07/calibration-results-2026-11-29.md). |
| Grove 3-Axis Digital Accelerometer (±1.5g) v1.3 | Estimate inclination at a fixed monitored point | Reported family uses MMA7660FC over I2C, expected `0x4C` | Level and known-angle batches are archived; intermediate angles were visually estimated and no accuracy guarantee is established. See [calibration evidence](../evidence/np-07/calibration-results-2026-11-29.md). |
| Grove LED Bar v2.1 | Main visible trail-condition indicator | Reported family uses MY9221 and fixed-colour segments | Operator confirmed physical status feedback on the Pi. Exact segment colour/order remains subject to the reported unit. See [NP-23](../evidence/np-23/README.md). |
| Grove Water Sensor v1.1 | Detect water contact at the monitored point | Analog via HAT ADC | Dry/wet calibration labels were clarified by the operator; raw captures and the classifier replay are preserved. Thresholds are experimental, not universal. See [calibration evidence](../evidence/np-07/calibration-results-2026-11-29.md). |

The LCD is the monochrome white-on-blue variant, not an RGB backlight display.
The LED bar is a segmented indicator, not an individually recolourable RGB strip.
The red LED button supplies the required push button; a separate plain button is
not required for this inventory.

## Initial driver investigation (12 November 2026)

The following notes describe the initial inventory investigation, not the current
implementation status. Subsequent acquisition and Raspberry Pi validation are
documented in [acquisition](../reference/acquisition.md), [NP-16](../evidence/np-16/README.md),
[NP-17](../evidence/np-17/README.md) and [NP-23](../evidence/np-23/README.md).

The original inspection of the Grove checkout under `~/grove.py` found:

- `grove/display/jhd1802.py` explicitly lists the white-on-blue 16x2 family and
  defaults to `0x3E`. Its constructor writes to the display; do not instantiate it
  merely to check whether a module imports.
- `grove/grove_ryb_led_button.py` uses two GPIO lines and active-low button input.
- `grove/grove_moisture_sensor.py` returns millivolts through `read_voltage`;
  ADC ratio/voltage is not calibrated soil water content.
- `grove/grove_water_sensor.py` contains contradictory wet/dry example thresholds
  between its documentation and executable example. Establish actual polarity
  and thresholds experimentally rather than copying either example.
- No matching MMA7660, LED bar or DHT implementation file was found in the limited
  local file-name searches performed. This is not proof that no usable package is
  installed. Select and verify Pi 5-compatible drivers before adding dependencies.

Do not install GrovePi code just because an official example imports `grovepi`:
this project has a Grove Base HAT, which is different hardware. Arduino and old
Raspberry Pi examples need adaptation to the actual Pi 5 backend.

## Configured connection plan (19 November 2026)

The software wiring constant and saved calibration records use this map. The
operator later reported physical Raspberry Pi validation of the integrated
station. The record establishes use of the configured map, not an independent
inspection of every connection or printed component revision. See
[the calibration guide](../guides/calibration.md) for setup and capture procedure.

| Module | Grove port label | BCM GPIO(s) / ADC channel | I2C address |
| --- | --- | --- | --- |
| Soil moisture | A0 | ADC channel 0 | HAT ADC `0x08`, verified |
| Water | A2 | ADC channel 2 | Via HAT ADC |
| Temperature/humidity | D5 | GPIO 5 | Not I2C for the expected DHT11 variant |
| Buzzer | D16 | GPIO 16 | — |
| Red LED button | D24 | LED GPIO 24 + button GPIO 25 | — |
| LED bar | D22 | Data GPIO 22 + clock GPIO 23 | — |
| LCD | Any I2C connector | Shared I2C bus | Expected `0x3E`, unverified |
| Accelerometer | Another I2C connector | Shared I2C bus | Expected `0x4C`, unverified |

Account for both signal wires on the LED bar and button connector. Do not assume
adjacent port labels represent independent, unused GPIOs: check the HAT pinout.
The LCD and accelerometer can share I2C if their actual addresses do not conflict;
check connector availability and power/signal compatibility before connecting.
Use the documented HAT connections; do not assume 5 V signals are safe on Pi GPIO.
Connect or move modules with Pi power disconnected.

## On-demand visitor feedback

Implemented in `src/naturepath/feedback.py` (`VisitorFeedbackController`) using
explicit non-colour-dependent LCD labels, LED bar bitmasks and bounded acoustic
pulses so trail status remains understandable without relying on colour alone:

- `good`: LCD `Trail: GOOD` + reason; LED bar mask `0x3FC` (all 8 green segments);
  1 short buzzer pulse (`0.08 s`) on button press.
- `caution`: LCD `Trail: CAUTION` + reason; LED bar mask `0x002` (one steady yellow segment);
  2 short buzzer pulses (`0.08 s` each) on button press.
- `poor`: LCD `Trail: POOR` + reason; LED bar mask `0x001` (one steady red segment);
  3 short buzzer pulses (`0.08 s` each) on button press.
- `unavailable`: LCD `Trail: UNAVAIL` + reason; LED bar alternates temporally
  between `0x002` (yellow) and `0x000` (off) every `0.6 s`; the explicit LCD
  label distinguishes unavailable from steady caution and from shutdown;
  1 distinct `0.14 s` notice pulse on button press.
- Button press: active-low GPIO 25 is debounced (`50 ms`) independently of slow
  sensor acquisition, lighting the integrated red LED (GPIO 24) for `0.5 s` and
  displaying the latest condition with bounded buzzer feedback.
- The LCD and bar show the condition for five seconds from the debounced press.
  A release followed by another press restarts the consultation. Configure the
  interval with collector `--info-display-s` or launcher environment variable
  `NATUREPATH_INFO_DISPLAY_S` (positive, finite seconds).
- Startup, expiry and shutdown blank both character rows and turn off the bar,
  button LED and buzzer. A recorded transition to zero captures cancels the
  active consultation on the next summary refresh. Acquisition continues while idle.
- The inventoried White on Blue v2.0 uses the monochrome character interface.
  Seeed's JHD1802 driver inherits an empty backlight hardware hook. The station
  blanks characters and the backlight may remain illuminated while powered.
  [JHD1802 driver](https://github.com/Seeed-Studio/grove.py/blob/master/grove/display/jhd1802.py)
  and [display base](https://github.com/Seeed-Studio/grove.py/blob/master/grove/display/base.py).

The [NP-23 physical validation report](../evidence/np-23/README.md#operator-confirmed-final-visitor-feedback)
records the observed behaviour on the Pi 5. For further physical checks, reset
a populated demo during a consultation and stop the collector during another.
Record character visibility, backlight behaviour, LED bar, button LED and buzzer
separately.

Segment positions, visibility, messages and timing must be tested with the real
bar/LCD. Do not rely on colour alone. Treat the MMA7660-family result as an
experimental inclination estimate after calibration, not a certified slope measure.

## Evidence status and remaining limits

The operator reported real Raspberry Pi validation of soil/water references,
acquisition, API and persistence, DHT fallback/recovery, MQTT publication and
visitor outputs. The linked reports state which revision and scenarios each run
covers; do not infer that every module revision or every wiring connection was
independently inspected. Calibration has one batch per labelled condition and
does not establish field accuracy or repeatability. The LCD backlight may stay
lit when its character rows are blank. See the [documentation index](../index.md#evidence-and-limitations)
for the complete evidence map and limitations.

## Manufacturer references

Checked 12 November 2026; family documentation supports the expected interfaces,
not proof that the reported physical revisions have been electronically identified.

- [Grove 16x2 LCD](https://wiki.seeedstudio.com/Grove-16x2_LCD_Series/)
- [Temperature and humidity / DHT11](https://wiki.seeedstudio.com/Grove-TemperatureAndHumidity_Sensor/)
- [±1.5g accelerometer / MMA7660FC](https://wiki.seeedstudio.com/Grove-3-Axis_Digital_Accelerometer-1.5g/)
- [LED bar / MY9221](https://wiki.seeedstudio.com/Grove-LED_Bar/)
- [LED button](https://wiki.seeedstudio.com/Grove-LED_Button/)
- [Water sensor](https://wiki.seeedstudio.com/Grove-Water_Sensor/)

For Pi 5 installation, retain the lab's compatible GPIO backend and existing
`--system-site-packages` venv. Do not replace it with legacy `RPi.GPIO` packages.
