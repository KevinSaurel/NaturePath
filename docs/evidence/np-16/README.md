# NP-16 Raspberry Pi validation — 9 December 2026

The station operator reported that all 113 automated tests passed on the Raspberry Pi.
During a separate physical check, a controlled DHT11 failure triggered Open-Meteo
fallback. When the sensor recovered, the station automatically resumed local readings.

| Phase | Source | Temperature | Relative humidity |
| --- | --- | ---: | ---: |
| Controlled DHT11 failure | Open-Meteo estimate | 11.90 °C | 62% |
| DHT11 recovery | Local DHT11 measurement | 22.30 °C | 39% |

Acquisition and physical visitor feedback continued working throughout the DHT11
failure. Network failure was covered by the [automated weather tests](../../../tests/test_weather.py)
only. A physical Internet outage remains untested.

The table records the operator's observations. The [example API responses](simulated-api.json)
come from a separate simulation run. The [weather guide](../../reference/weather.md) includes
the steps to repeat the physical check.
