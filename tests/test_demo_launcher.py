"""Run the final launcher with the simulator, real Mosquitto and a subscriber."""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

try:
    from paho.mqtt.client import CallbackAPIVersion
except ImportError:
    CallbackAPIVersion = None


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@unittest.skipUnless(CallbackAPIVersion and shutil.which('mosquitto') and shutil.which('mosquitto_sub'),
                     'requires mqtt extra and Mosquitto executables')
class DemoLauncherTest(unittest.TestCase):
    def test_owned_and_reused_brokers_outage_restart_and_shutdown(self):
        with tempfile.TemporaryDirectory() as directory:
            port = free_port()
            api_port = free_port()
            while api_port == port:
                api_port = free_port()
            env = dict(os.environ, PYTHON_BIN=sys.executable, API_PORT=str(api_port),
                       API_HOST='127.0.0.1', NATUREPATH_DB_PATH=directory + '/demo.db',
                       NATUREPATH_INTERVAL='.2', NATUREPATH_HEALTH_INTERVAL_SECONDS='.2',
                       NATUREPATH_MQTT_PORT=str(port), NATUREPATH_MQTT_HOST='127.0.0.1',
                       NATUREPATH_MQTT_TOPIC='test/demo/cycles')
            env.pop('NATUREPATH_MQTT_ENABLED', None)

            def launch(args):
                proc = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.addCleanup(stop, proc)
                return proc

            def stop(proc):
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(8)

            def get(path):
                with urlopen(f'http://127.0.0.1:{api_port}/api/v1/{path}', timeout=2) as response:
                    return json.load(response)

            def receive():
                output = subprocess.check_output(['mosquitto_sub', '-h', '127.0.0.1', '-p', str(port),
                                                  '-t', env['NATUREPATH_MQTT_TOPIC'], '-C', '1', '-W', '8'])
                return json.loads(output)

            def until(check):
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    try:
                        value = check()
                        if value:
                            return value
                    except OSError:
                        pass
                    time.sleep(.1)
                self.fail('Timed out waiting for ' + check.__name__)

            def publisher():
                return get('system/health')['services']['mqtt']['publisher_status']

            demo = launch(['bash', 'start-demo.sh', '--simulate'])
            until(lambda: publisher() == 'publishing')
            first = receive()
            key = first['sample']['sample_id']
            self.assertEqual(first['classification']['sample_id'], key)
            demo.send_signal(signal.SIGINT)
            self.assertEqual(demo.wait(8), 130)
            with self.assertRaises(OSError):
                socket.create_connection(('127.0.0.1', port), timeout=.5)
            self.assertTrue(Path(env['NATUREPATH_DB_PATH']).exists())

            broker = launch(['mosquitto', '-p', str(port)])
            def broker_ready():
                with socket.create_connection(('127.0.0.1', port), timeout=.5):
                    return True
            until(broker_ready)
            demo = launch(['bash', 'start-demo.sh', '--simulate'])
            until(lambda: publisher() == 'publishing')
            self.assertIn(key, [c['sample']['sample_id'] for c in get('history')['cycles']])
            stop(broker)
            until(lambda: get('system/health')['services']['mqtt']['status'] == 'unavailable')
            until(lambda: publisher() == 'disconnected')
            current = get('measurements')['sample_id']
            until(lambda: get('measurements')['sample_id'] != current)
            broker = launch(['mosquitto', '-p', str(port)])
            until(broker_ready)
            self.assertNotEqual(receive()['sample']['sample_id'], key)
            until(lambda: publisher() == 'publishing')
            demo.send_signal(signal.SIGINT)
            self.assertEqual(demo.wait(8), 130)
            self.assertIsNone(broker.poll())
            stop(broker)

            dev = launch(['bash', 'start-dev.sh', '--simulate'])
            until(lambda: publisher() == 'disabled')
            self.assertEqual(get('system/health')['services']['mqtt']['status'], 'disabled')
            dev.send_signal(signal.SIGINT)
            self.assertEqual(dev.wait(8), 130)
