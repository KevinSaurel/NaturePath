"""Optional MQTT contract and loopback recovery checks, without GPIO or Flask."""
import importlib.util
import json
import os
import shutil
import sqlite3
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from naturepath.mqtt import mqtt_output
from naturepath.storage import Database, cycles


try:
    HAS_PAHO = importlib.util.find_spec('paho.mqtt.client') is not None
except ModuleNotFoundError:
    HAS_PAHO = False


class MqttSettingsTest(unittest.TestCase):
    def test_disabled_does_not_import_optional_client(self):
        with patch.dict(os.environ, {}, clear=True), patch.dict(sys.modules, {'paho.mqtt': None}):
            with mqtt_output() as publish:
                self.assertIsNone(publish)
            os.environ['NATUREPATH_MQTT_ENABLED'] = '1'
            with self.assertRaisesRegex(ValueError, 'mqtt extra'), mqtt_output():
                pass

    @unittest.skipUnless(HAS_PAHO, 'requires mqtt extra')
    def test_invalid_settings_before_opening_connection(self):
        for key, value in [('ENABLED', 'typo'), ('PORT', '65536'), ('QOS', '-1'),
                           ('HOST', ' '), ('TOPIC', 'station/#')]:
            with self.subTest(key=key), patch.dict(os.environ, {'NATUREPATH_MQTT_ENABLED': '1',
                     'NATUREPATH_MQTT_' + key: value}, clear=True):
                with self.assertRaises(ValueError), mqtt_output():
                    pass

    @unittest.skipUnless(HAS_PAHO, 'requires mqtt extra')
    def test_slow_connection_keeps_only_latest_unsent_cycle(self):
        release, delivered = Event(), Event()
        client = Mock()
        client.connect.side_effect = lambda *a, **kw: release.wait(5)
        client.loop.return_value = 0
        client.is_connected.return_value = True
        client.want_write.return_value = False
        client.publish.side_effect = lambda *a, **kw: delivered.set()
        with patch.dict(os.environ, {'NATUREPATH_MQTT_ENABLED': '1'}, clear=True), patch(
                'paho.mqtt.client.Client', return_value=client), mqtt_output() as publish:
            for number in range(100):
                publish({'number': number})
            client.publish.assert_not_called()
            release.set()
            self.assertTrue(delivered.wait(2))
        client.publish.assert_called_once_with('naturepath/v1/cycles', '{"number":99}', qos=0, retain=False)
        client.max_queued_messages_set.assert_called_once_with(8)


@unittest.skipUnless(HAS_PAHO and shutil.which('mosquitto') and shutil.which('mosquitto_sub'),
                     'requires mqtt extra, mosquitto and mosquitto_sub on PATH')
class BrokerTest(unittest.TestCase):
    def test_collector_without_flask_persistence_failure_and_broker_restart(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        parent = Path(directory.name) / 'storage'
        parent.touch()  # A regular file in place of the parent forces SQLite writes to fail.
        db = Database(parent / 'simulation.db', 'simulation')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = str(sock.getsockname()[1])
        topic = 'np17/test/cycles'
        config = Path(directory.name) / 'mosquitto.conf'
        config.write_text(f'listener {port} 127.0.0.1\nallow_anonymous true\n')

        def launch(args, **kwargs):
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
            self.addCleanup(stop, proc)
            return proc

        def stop(proc):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    self.fail('Process did not stop cleanly')

        def start_broker():
            proc = launch(['mosquitto', '-c', str(config)])
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                self.assertIsNone(proc.poll(), 'Mosquitto exited during startup')
                try:
                    with socket.create_connection(('127.0.0.1', int(port)), timeout=.1):
                        return proc
                except OSError:
                    time.sleep(.025)
            self.fail('Broker did not start')

        def receive():
            payload = subprocess.check_output(['mosquitto_sub', '-h', '127.0.0.1', '-p', port,
                                               '-q', '1', '-t', topic, '-C', '1', '-W', '12'],
                                              text=True, timeout=15)
            return json.loads(payload)

        env = dict(os.environ, NATUREPATH_MODE=db.mode, NATUREPATH_DB_PATH=str(db.path),
                   NATUREPATH_MQTT_ENABLED='1', NATUREPATH_MQTT_HOST='127.0.0.1',
                   NATUREPATH_MQTT_PORT=port, NATUREPATH_MQTT_TOPIC=topic, NATUREPATH_MQTT_QOS='1')
        collector = launch([sys.executable, '-m', 'naturepath.collector', '--interval', '.2',
                            '--node-id', 'np17-test'], env=env)
        broker = start_broker()
        first = receive()
        self.assertEqual(first['classification']['state'], 'good')
        self.assertEqual(first['sample']['node_id'], 'np17-test')
        self.assertEqual(first['sample']['sample_id'], first['classification']['sample_id'])
        self.assertFalse(db.path.exists())
        parent.unlink()
        parent.mkdir()
        stop(broker)
        after_stop = time.time()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                if db.path.exists() and cycles(db, start=after_stop):
                    break
            except sqlite3.DatabaseError:
                pass  # The first schema transaction may still be in progress.
            time.sleep(.05)
        else:
            self.fail('No cycle persisted during the broker outage')
        start_broker()
        resumed = receive()
        # MQTT is allowed to arrive before the corresponding SQLite commit.
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if resumed in cycles(db, limit=50):
                break
            time.sleep(.025)
        else:
            self.fail('Published sample and classification differ from SQLite history')
        self.assertNotEqual(first['sample']['sample_id'], resumed['sample']['sample_id'])
        self.assertIsNone(collector.poll())
