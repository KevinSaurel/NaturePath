"""Optional best-effort MQTT output for complete station cycles."""
import logging
import os
import time
from pathlib import Path
from collections import deque
from contextlib import contextmanager
from threading import Event, Thread

from .storage import encode


def broker_from_env():
    """Return the configured publisher endpoint, or None when disabled."""
    enabled = os.getenv('NATUREPATH_MQTT_ENABLED', '0')
    if enabled == '0':
        return None
    if enabled != '1':
        raise ValueError('NATUREPATH_MQTT_ENABLED must be 0 or 1')
    host = os.getenv('NATUREPATH_MQTT_HOST', '127.0.0.1').strip()
    port = int(os.getenv('NATUREPATH_MQTT_PORT', '1883'))
    if not host or not 1 <= port <= 65535:
        raise ValueError('MQTT requires a host and a port from 1 to 65535')
    return host, port


def publication_settings():
    topic = os.getenv('NATUREPATH_MQTT_TOPIC', 'naturepath/v1/cycles')
    qos = int(os.getenv('NATUREPATH_MQTT_QOS', '0'))
    if not topic.strip() or any(c in topic for c in ('+', '#', '\0')) or len(topic.encode()) > 65535:
        raise ValueError('MQTT requires a non-empty publish topic without wildcards')
    if qos not in (0, 1, 2):
        raise ValueError('MQTT QoS must be 0, 1 or 2')

    return topic, qos


def probe_broker(host, port):
    """Require a successful MQTT CONNACK from the launcher endpoint."""
    from paho.mqtt import client as mqtt

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect_timeout = 0.5
    try:
        client.connect(host, port)
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            if client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                break
            if client.is_connected():
                return
        raise OSError('MQTT broker did not accept the connection')
    finally:
        client.disconnect()


@contextmanager
def mqtt_output():
    """Yield a non-blocking cycle sink, or None when MQTT is disabled."""
    broker = broker_from_env()
    if broker is None:
        yield None
        return
    host, port = broker
    try:
        from paho.mqtt import client as mqtt
    except ImportError as exc:
        raise ValueError('MQTT requires the NaturePath mqtt extra') from exc

    topic, qos = publication_settings()

    # One producer and one consumer. Appends replace an unsent older cycle.
    latest = deque(maxlen=1)
    stop = Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.max_queued_messages_set(8)
    client.connect_timeout = 3

    status_path = os.getenv('NATUREPATH_PUBLISHER_STATUS_FILE')
    last_state, last_write = None, 0.0

    def report(state):
        nonlocal last_state, last_write
        if not status_path:
            return
        now = time.monotonic()
        if state == last_state and now - last_write < 5:
            return
        path = Path(status_path)
        temporary = path.with_suffix('.tmp')
        try:
            temporary.write_text(encode(dict(state=state, timestamp=time.time())), encoding='utf-8')
            temporary.replace(path)
        except OSError as exc:
            logging.warning('Publisher health update failed: %s', exc)
        last_state, last_write = state, now

    def connected(client, userdata, flags, reason, properties):
        report('disconnected' if reason.is_failure else 'connected')

    def published(client, userdata, mid, reason, properties):
        report('failed' if reason.is_failure else 'publishing')

    client.on_connect = connected
    client.on_publish = published

    def send():
        delay = 1
        while not stop.is_set():
            try:
                client.connect(host, port, keepalive=30)
                while not stop.is_set() and client.loop(timeout=0.1) == mqtt.MQTT_ERR_SUCCESS:
                    if client.is_connected():
                        delay = 1
                        if latest and not client.want_write():
                            cycle = latest.popleft()
                            result = client.publish(topic, encode(cycle), qos=qos, retain=False)
                            if result is not None and result.rc != mqtt.MQTT_ERR_SUCCESS:
                                report('failed')
            except (OSError, ValueError) as exc:
                logging.warning('MQTT connection or publication failed: %s', exc)
            finally:
                client.disconnect()
                report('disconnected')
            stop.wait(delay)
            delay = min(delay * 2, 30)

    worker = Thread(target=send, name='mqtt-publisher', daemon=True)
    worker.start()
    try:
        yield latest.append
    finally:
        stop.set()
        worker.join(timeout=4)
