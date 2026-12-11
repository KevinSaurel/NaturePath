# Academic scope

NaturePath was developed for the University of Deusto's 2026–27 IoT Challenge,
*Reconnecting with Nature*. The proposal focused on inclusive access to trails
by giving visitors information about temporary environmental conditions at the
point of use.

## What the prototype delivers

- A Raspberry Pi 5 reads analogue, GPIO and I²C devices and turns local
  measurements into an experimental condition score with reasons and an
  explicit unavailable state.
- A visitor presses a button to request LCD, LED bar and buzzer feedback. The
  station measures environmental conditions and uses no cameras, microphones
  or visitor tracking.
- SQLite and a versioned Flask JSON API support an operator dashboard with
  current conditions, history and recent statistics.

The project grew beyond the moisture-first MVP to include surface water, ambient
temperature and humidity, and inclination. It also adds Open-Meteo as a fallback
for ambient context, optional local MQTT telemetry, an OpenAPI contract, system
health monitoring, a recorded five-point demonstration with an interactive backoffice and autonomous systemd deployment on one station. See the [final assessment traceability](https://github.com/KevinSaurel/NaturePath/blob/main/docs/project/requirements.md#final-project-assessment-traceability).

## Future work

The prototype runs locally on a USB-C-powered Pi. A permanent outdoor network
would require distributed low-power nodes, weather-resistant enclosures and a
power and maintenance plan. LoRaWAN and solar power remain proposals. Field
calibration and visitor comprehension still need evaluation. See the [original
proposal](https://github.com/KevinSaurel/NaturePath/blob/main/docs/project/challengeIoT_groupXX-1.pdf)
and [requirements traceability](https://github.com/KevinSaurel/NaturePath/blob/main/docs/project/requirements.md).
