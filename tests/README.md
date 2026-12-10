# Automated and physical verification

## Run the automated suite

Use Python 3.11 or newer from the repository root:

```bash
python -m pip install -e ".[mqtt,dht]"
PYTHONPATH=src python -m unittest discover -s tests -v
```

Run `node --test tests/monitoring_dashboard.cjs` for the dashboard rendering regression
and `node --check src/naturepath/static/monitoring.js` for JavaScript syntax.

The optional extras are needed only for the MQTT/DHT-specific paths. Most tests
use fakes, temporary SQLite databases, Flask's test client or explicit simulation;
the suite does not activate physical GPIO/I2C devices. The Mosquitto integration
test also requires `mosquitto` and `mosquitto_sub` on `PATH`.

Coverage includes acquisition contracts and device ownership, calibration and
evidence export, classification boundaries/freshness, feedback timing, storage and
API contracts/migrations, process behavior, monitoring dashboard responses,
weather fallback, recorded-trail aggregation and optional MQTT delivery. See the
individual `test_*.py` modules for focused commands and scenarios.

The operator reported 117/117 tests passing on the Raspberry Pi during the
NP-17 validation. See the [Pi report](../docs/evidence/np-17/README.md) for the
scope and physical observations. That report is not an independent team
reproduction or a blanket hardware certification.

## Evidence boundaries

Automated simulation, source/static review and physical operator observations are
different evidence types. Passing tests do not verify wiring, a sensor revision,
calibration accuracy, service boot behavior or independent reproducibility. The
[documentation index](../docs/index.md#evidence-and-limitations) links the
calibration and Raspberry Pi reports. No hardware-dependent test should be run
without the Pi, a confirmed wiring map, device ownership preflight and operator
authorization.
