"""Exercise both public module entry points over loopback, without hardware."""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from naturepath.storage import Database, cycles


class ProcessTest(unittest.TestCase):
    def test_independent_restarts_and_durable_history(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, NATUREPATH_MODE='simulation',
                       NATUREPATH_DB_PATH=str(Path(directory) / 'station.db'),
                       NATUREPATH_MAX_AGE_SECONDS='86400', NATUREPATH_MAX_SAMPLES='10000')
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            url = f'http://127.0.0.1:{port}/api/v1/'
            processes = []

            def launch(module, *args):
                process = subprocess.Popen([sys.executable, '-m', 'naturepath.' + module, *args],
                                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                           text=True)
                processes.append(process)
                return process

            def stop(process, expected=0):
                process.terminate()
                self.assertEqual(process.wait(timeout=5), expected)

            def read(route):
                with urlopen(url + route, timeout=1) as response:
                    return json.load(response)

            def until(check):
                deadline = time.monotonic() + 6
                while time.monotonic() < deadline:
                    try:
                        result = check()
                        if result:
                            return result
                    except URLError:
                        pass
                    time.sleep(.025)
                self.fail('Timed out waiting for station: ' + str(
                    [p.stderr.read() for p in processes if p.poll() is not None]))

            try:
                api = launch('api', '--port', str(port))
                station = launch('collector', '--interval', '0.2')
                until(lambda: read('status')['state'] == 'good')
                stop(station)
                saved = read('measurements')['sample_id']
                expired = until(lambda: read('status')['last_known'])
                self.assertEqual(expired['classification_id'], saved)
                stop(api, -signal.SIGTERM)
                station = launch('collector', '--interval', '0.2')
                api = launch('api', '--port', str(port))
                until(lambda: read('measurements')['sample_id'] != saved)
                stop(api, -signal.SIGTERM)
                db = Database(Path(env['NATUREPATH_DB_PATH']), 'simulation')
                previous = cycles(db)[0]['sample']['sample_id']
                until(lambda: cycles(db)[0]['sample']['sample_id'] != previous)
                api = launch('api', '--port', str(port))
                history = until(lambda: read('history')['cycles'])
                self.assertIn(saved, [cycle['sample']['sample_id'] for cycle in history])
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=5)
                    process.stderr.close()
