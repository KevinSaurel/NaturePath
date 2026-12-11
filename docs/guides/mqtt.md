# Optional live MQTT telemetry

The collector can publish each classified cycle to a local Mosquitto broker.
An independent subscriber receives one UTF-8 JSON object with the same
`sample` and `classification` objects as a cycle in `/api/v1/history`.
It includes node, mode, UTC timestamps, sensor values, units, quality, errors
and the LTCI score, state and reasons. The collector assigns one UUID before
either output. The sample ID, classification's sample ID and classification ID
match, including when SQLite cannot save the cycle.

## Run a local demonstration

On the Pi, install the broker and subscriber and add the MQTT extra to the
environment that runs the collector. The commands below use the lab environment.

```bash
sudo apt install mosquitto mosquitto-clients
~/grove_env/bin/python -m pip install -e '.[mqtt]'
```

For the complete Pi demonstration, run `bash start-demo.sh` from the repository root.
The [development guide](development.md#run-on-a-raspberry-pi) covers launcher-managed broker startup/shutdown. In [systemd mode](development.md#run-with-systemd), Mosquitto is an independent OS service; the collector publishes without Flask. Stopping the collector leaves the broker running but without new NaturePath cycles. Stopping the API does not stop MQTT. Stopping the broker does not stop acquisition or persistence; publisher retries resume when the broker returns.

For a standalone recovery test, run a separate Mosquitto process in a terminal
on an unused port. Mosquitto 2.x started this way listens on loopback. Keep the
terminal open so you can stop and restart this broker during validation.

```bash
mosquitto -p 18883
```

In a second terminal, start an independent subscriber. This prints one JSON
cycle per line. Add `-C 1` to capture a single cycle.

```bash
mosquitto_sub -h 127.0.0.1 -p 18883 -t naturepath/v1/cycles -q 1
```

From the repository root in another terminal, run the collector alone. The
example uses simulated sensors and a new temporary directory for SQLite.

```bash
export NATUREPATH_MQTT_ENABLED=1 NATUREPATH_MQTT_PORT=18883
export NATUREPATH_MODE=simulation
export NATUREPATH_DB_PATH="$(mktemp -d)/station.db"
~/grove_env/bin/python -m naturepath.collector --node-id mqtt-demo
```

| Collector setting | Default | Meaning |
| --- | --- | --- |
| `NATUREPATH_MQTT_ENABLED` | `0` | Set to `1` to enable. The default runs without Paho or a broker. |
| `NATUREPATH_MQTT_HOST` | `127.0.0.1` | Broker hostname or IP address |
| `NATUREPATH_MQTT_PORT` | `1883` | Broker TCP port, 1–65535 |
| `NATUREPATH_MQTT_TOPIC` | `naturepath/v1/cycles` | Publish topic, without wildcards |
| `NATUREPATH_MQTT_QOS` | `0` | MQTT QoS 0, 1 or 2 |

The collector hands the latest cycle to a worker before attempting persistence.
The worker owns JSON encoding, socket I/O and reconnects. An unsent cycle can be
replaced by a newer one. Paho's QoS 1/2 queue is capped at eight messages.
Retries back off from one to thirty seconds. While disconnected, the collector
continues sampling and providing visitor feedback. Messages use retain=false.
Subscribers can see gaps or redelivery and can correlate by sample ID. The
collector and Pi must be running to produce new telemetry.

## Reproduce the Raspberry Pi checks

On 9 December 2026 the operator confirmed five-second MQTT telemetry from real
sensors with Flask stopped. The [Pi validation report](../evidence/np-17/README.md)
records the identifier check, broker restart, controlled SQLite failure,
physical visitor feedback and the 117-test result.

1. Complete the [hardware preflight](../reference/acquisition.md#real-pi-check-and-three-minute-run).
   Stop the simulation collector. In the collector shell set
   `NATUREPATH_MODE=hardware` and `NATUREPATH_DB_PATH="$(mktemp -d)/station.db"`.
   Use the same MQTT settings and collector command. Leave Flask stopped and
   capture two subscriber messages. Verify hardware mode, increasing timestamps,
   distinct IDs across cycles and matching IDs within each cycle.
2. With the collector running, stop the foreground broker with Ctrl-C.
   Press the station button and record the feedback. Check the latest two cycles
   in the collector's database using the same environment in a separate shell:
   `~/grove_env/bin/python -c 'from naturepath.storage import Database, cycles; print([c["sample"]["timestamp"] for c in cycles(Database.from_env(), limit=2)])'`.
   Repeat after two sample intervals to confirm acquisition and persistence continue.
3. Restart the broker on 18883. Start the subscriber again if needed. Record a
   fresh message from the same collector process and compare its ID to history.
4. To demonstrate failed persistence, stop only the collector. Use a disposable
   regular file as the parent of the configured database path:
   `export NATUREPATH_DB_PATH="$(mktemp)/station.db"`. Restart the collector.
   Record the persistence error, two new MQTT cycles and physical visitor feedback.
   Stop the demonstration and restore the usual database setting.

## Development evidence

The loopback regression launches a simulated collector, Mosquitto and a separate
`mosquitto_sub` process with Flask stopped. It receives JSON while the database
path is unusable, restores storage, checks that a cycle is persisted during a
broker outage, restarts the broker, and compares a newly received cycle with
the complete SQLite history entry. Run it from the repository root with the
MQTT extra installed and both Mosquitto executables on PATH:

```bash
python -m unittest discover -s tests -p test_mqtt.py -v
```

On 9 December 2026 this broker regression passed on Linux with simulated sensors,
Mosquitto 2.0.18 and Paho 2.2.0. A separate run started the collector before
the broker, observed the initial refusal, then started Mosquitto and received
a QoS 2 message without restarting the collector. The [subscriber capture](../evidence/np-17/subscriber-cycle.json)
matches its SQLite history entry and is formatted for readability.
