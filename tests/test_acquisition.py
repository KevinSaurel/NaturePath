"""NP-08 regression tests: all devices are simulated or injected."""
import copy
import fcntl
import io
import json
import os
import select
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import ExitStack, redirect_stderr
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from naturepath import acquisition
from naturepath.hardware import Hardware, SimulatedHardware
from naturepath.ownership import hardware_lease
from naturepath.sample import UNITS, level_reference, make_sample

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'docs/evidence/np-07/profile.json'


class SampleTests(unittest.TestCase):
    def setUp(self):
        self.readings = SimulatedHardware().read()
        for reading in self.readings.values():
            reading['measured_at'] = 100
        self.reference = level_reference(None, 'simulation')

    def sample(self, now=100, interval=1):
        return make_sample(self.readings, node_id='ridge', mode='simulation',
                           interval=interval, now=now, reference=self.reference)

    def test_contract_round_trip(self):
        sample = json.loads(json.dumps(self.sample(), allow_nan=False))
        self.assertEqual((sample['schema_version'], sample['mode'], sample['node_id']),
                         (1, 'simulation', 'ridge'))
        self.assertEqual(sample['timestamp'], '1970-01-01T00:01:40+00:00')
        for name, units in UNITS.items():
            sensor = sample['sensors'][name]
            self.assertEqual(sensor['units'], units)
            self.assertEqual(sensor['values'], {k: self.readings[name][k] for k in units})
            self.assertEqual(sensor['measured_at'], sample['timestamp'])
            self.assertTrue(sensor['valid'])
            self.assertIsNone(sensor['error'])

    def test_documented_examples_follow_v1_and_cover_quality_states(self):
        examples = json.loads((ROOT / 'docs/examples/acquisition-v1.json').read_bytes())
        baseline = self.sample()
        qualities = set()
        for sample in examples.values():
            self.assertEqual(set(sample), set(baseline))
            self.assertEqual(sample['schema_version'], 1)
            self.assertEqual(set(sample['sensors']), set(UNITS))
            for name, sensor in sample['sensors'].items():
                self.assertEqual(set(sensor), set(baseline['sensors'][name]))
                self.assertEqual(set(sensor['values']), set(UNITS[name]))
                self.assertEqual(sensor['units'], UNITS[name])
                self.assertEqual(sensor['valid'], sensor['quality'] == 'fresh')
                self.assertEqual(sensor['error'] is None, sensor['valid'])
                qualities.add(sensor['quality'])
        self.assertEqual(qualities, {'fresh', 'invalid', 'missing', 'stale'})

    def test_dht_cache_keeps_original_observation_and_ages_independently(self):
        hw = Hardware.__new__(Hardware)
        hw.env_last, hw.env_result = 1, self.readings['environment']
        with patch('naturepath.hardware.time.monotonic', return_value=2):
            self.readings['environment'] = hw._environment()
        sensors = self.sample(now=106)['sensors']
        env = sensors['environment']
        self.assertEqual(env['measured_at'], '1970-01-01T00:01:40+00:00')
        self.assertEqual((env['age_s'], env['max_age_s'], env['cached']), (6, 6, True))
        self.assertTrue(env['valid'])
        self.assertFalse(sensors['moisture']['valid'])
        self.assertEqual(self.sample(now=107)['sensors']['environment']['quality'], 'stale')

    def test_missing_invalid_future_and_nonfinite_are_local(self):
        del self.readings['water']
        self.readings['moisture']['measured_at'] = 101
        self.readings['environment']['humidity_pct'] = float('nan')
        self.readings['button'] = {'ok': False, 'error': 'GPIO failure'}
        sensors = self.sample()['sensors']
        self.assertEqual(sensors['water']['quality'], 'missing')
        self.assertEqual(sensors['water']['values'], {'raw': None, 'millivolts': None})
        for name in ('moisture', 'environment', 'button'):
            self.assertFalse(sensors[name]['valid'])
            self.assertEqual(sensors[name]['quality'], 'invalid')
            self.assertTrue(sensors[name]['error'])
        self.assertIsNone(sensors['button']['measured_at'])
        self.assertTrue(sensors['accelerometer']['valid'])
        json.dumps(sensors, allow_nan=False)

    def test_lazy_dht_driver_cannot_steal_sigterm_even_on_init_failure(self):
        from naturepath.hardware import _new_dht

        for fails in (False, True):
            received = []
            def owner(signum, frame):
                received.append(signum)

            def construct(*args, **kwargs):
                signal.signal(signal.SIGTERM, lambda *_: self.fail('Driver handled SIGTERM'))
                signal.raise_signal(signal.SIGTERM)
                if fails:
                    raise OSError('DHT init')
                return 'device'

            previous = signal.signal(signal.SIGTERM, owner)
            try:
                with patch.dict(sys.modules, adafruit_dht=SimpleNamespace(DHT11=construct),
                                board=SimpleNamespace(D5=5)):
                    if fails:
                        with self.assertRaisesRegex(OSError, 'DHT init'):
                            _new_dht()
                    else:
                        self.assertEqual(_new_dht(), 'device')
                self.assertIs(signal.getsignal(signal.SIGTERM), owner)
                self.assertEqual(received, [signal.SIGTERM])
            finally:
                signal.signal(signal.SIGTERM, previous)

    def test_real_driver_isolates_individual_failure_and_stamps_success(self):
        hw = Hardware.__new__(Hardware)
        hw._adc = Mock(side_effect=[OSError('A0 failed'), {'raw': 0, 'millivolts': 0}])
        hw._accel = Mock(return_value={})
        hw._environment = Mock(return_value={'measured_at': 10})
        hw._button = Mock(return_value={'pressed': False})
        with patch('naturepath.hardware.time.time', return_value=20):
            readings = hw.read()
        self.assertIn('A0 failed', readings['moisture']['error'])
        self.assertEqual(readings['water']['measured_at'], 20)
        self.assertEqual(readings['environment']['measured_at'], 10)
        self.assertTrue(readings['button']['ok'])

    def test_real_profile_preserves_axes_and_original_tilt(self):
        self.reference = level_reference(PROFILE, 'hardware')
        self.assertEqual(self.reference['status'], 'applied')
        original = copy.deepcopy(self.readings)
        sample = make_sample(self.readings, mode='hardware', node_id='ridge', interval=5,
                             now=100, reference=self.reference)
        self.assertEqual(self.readings, original)
        self.assertEqual(sample['sensors']['accelerometer']['values']['tilt_deg'], 0)
        self.assertAlmostEqual(sample['calibrated_tilt_deg'], 5.306, delta=0.1)
        self.assertEqual(level_reference(PROFILE, 'simulation')['status'], 'incompatible')

    def test_profile_failures_allow_raw_telemetry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'profile.json'
            self.assertEqual(level_reference(path, 'hardware')['status'], 'missing')
            data = json.loads(PROFILE.read_bytes())
            for content, status in [
                ('{', 'invalid'), ('null', 'invalid'),
                (json.dumps({**data, 'wiring': {}}), 'incompatible'),
                (json.dumps({**data, 'sensors': {}}), 'invalid'),
            ]:
                path.write_text(content)
                self.reference = level_reference(path, 'hardware')
                self.assertEqual(self.reference['status'], status)
                self.assertIsNone(self.sample()['calibrated_tilt_deg'])
            data['sensors']['accelerometer']['reference_g'] = [0, 0, 0]
            path.write_text(json.dumps(data))
            self.assertEqual(level_reference(path, 'hardware')['status'], 'invalid')


class CollectorTests(unittest.TestCase):
    def test_periodic_schedule_skips_elapsed_ticks(self):
        for interval, elapsed, expected in [(5, 0.2, [0, 5, 10]), (2, 5, [0, 6, 12])]:
            with self.subTest(interval=interval):
                clock = 0
                starts = []
                stop = Mock()
                stop.is_set.side_effect = lambda: len(starts) >= 3

                def wait(seconds):
                    nonlocal clock
                    clock += seconds

                def emit(sample):
                    nonlocal clock
                    starts.append(clock)
                    clock += elapsed

                stop.wait.side_effect = wait
                acquisition.collect(SimulatedHardware(), threading.RLock(), stop, emit,
                                    node_id='test', interval=interval, monotonic=lambda: clock)
                self.assertEqual(starts, expected)

    def test_invalid_configuration_precedes_device_access(self):
        self.enterContext(redirect_stderr(io.StringIO()))
        for args in (['--interval', '0'], ['--interval', 'nan'], ['--node-id', ' ']):
            with patch.object(acquisition, 'open_device') as device, self.assertRaises(SystemExit):
                acquisition.main(args)
            device.assert_not_called()

    def test_no_simulation_on_hardware_failure_and_reacquire_after_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.enterContext(patch('naturepath.ownership.SYSTEM_LOCK', root / 'system.lock'))
            self.enterContext(patch.object(acquisition, 'hardware_lease',
                                          side_effect=lambda: hardware_lease(root)))
            simulation = self.enterContext(patch.object(acquisition, 'SimulatedHardware'))
            with redirect_stderr(io.StringIO()), \
                    patch.object(acquisition, 'Hardware', side_effect=OSError('I2C unavailable')):
                self.assertEqual(acquisition.main([]), 1)
            for failure in ('read', 'emit', 'close'):
                device = Mock(mode='hardware')
                device.read.return_value = {}
                emit = Mock()
                if failure == 'emit':
                    emit.side_effect = RuntimeError('emit')
                else:
                    getattr(device, failure).side_effect = RuntimeError(failure)
                with patch.object(acquisition, 'Hardware', return_value=device):
                    with self.assertRaisesRegex(RuntimeError, failure):
                        with acquisition.open_device() as (hw, lock):
                            if failure != 'close':
                                acquisition.collect(hw, lock, threading.Event(), emit, node_id='n')
                device.close.assert_called_once()
                with hardware_lease(root):
                    pass
            simulation.assert_not_called()

    def test_cross_process_workbench_blocks_collector_even_with_other_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            system_lock = root / 'system.lock'
            script = """
import sys, time
from pathlib import Path
from naturepath import ownership
from naturepath.calibration import Workbench
from naturepath.hardware import SimulatedHardware
ownership.SYSTEM_LOCK = Path(sys.argv[1])
bench = Workbench(sys.argv[2], factory=SimulatedHardware)
bench.start()
while not bench.latest and not bench.error:
    time.sleep(0.01)
print(bench.error or 'ready', flush=True)
try:
    input()
finally:
    bench.stop()
"""
            with subprocess.Popen([sys.executable, '-c', script, str(system_lock), str(root/'wb')],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
                try:
                    self.assertTrue(select.select([child.stdout], [], [], 5)[0])
                    self.assertEqual(child.stdout.readline().strip(), 'ready')
                    with patch('naturepath.ownership.SYSTEM_LOCK', system_lock), \
                            patch.object(acquisition, 'hardware_lease',
                                         side_effect=lambda: hardware_lease(root/'collector')), \
                            patch.object(acquisition, 'Hardware') as device:
                        with self.assertRaisesRegex(RuntimeError, 'Hardware busy'):
                            with acquisition.open_device():
                                self.fail('Collector acquired occupied hardware')
                        device.assert_not_called()
                        with acquisition.open_device(True) as (sim, _):
                            self.assertEqual(sim.mode, 'simulation')
                finally:
                    child.communicate('\n', timeout=5)
            with patch('naturepath.ownership.SYSTEM_LOCK', system_lock), hardware_lease(root):
                pass

    def test_legacy_lock_and_partial_acquire_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch('naturepath.ownership.SYSTEM_LOCK', root / 'system.lock'):
                with (root / '.hardware.lock').open('a') as legacy:
                    fcntl.flock(legacy, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    with self.assertRaisesRegex(RuntimeError, 'Hardware busy'):
                        hardware_lease(root)
                    # Failure on the second lock must have released the first.
                    with hardware_lease(root / 'other'):
                        pass
                with hardware_lease(root):
                    pass

    def test_default_interval_mode_and_signal_handler_restoration(self):
        previous = [signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)]
        device = Mock(mode='hardware')
        with patch.object(acquisition, 'hardware_lease', side_effect=ExitStack), \
                patch.object(acquisition, 'Hardware', return_value=device), \
                patch.object(acquisition, 'collect') as collect:
            self.assertEqual(acquisition.main([]), 0)
        self.assertIs(collect.call_args.args[0], device)
        self.assertEqual(collect.call_args.kwargs['interval'], 5)
        device.close.assert_called_once()
        self.assertEqual(previous, [signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM)])

    def test_cli_emits_json_and_exits_on_both_signals(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            args = [sys.executable, '-m', 'naturepath.acquisition', '--simulate',
                    '--node-id', 'pi-test', '--interval', '0.05']
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                try:
                    lines = []
                    for _ in range(2):
                        self.assertTrue(select.select([proc.stdout], [], [], 5)[0])
                        lines.append(json.loads(proc.stdout.readline()))
                    os.kill(proc.pid, sig)
                    _, errors = proc.communicate(timeout=3)
                    self.assertEqual((proc.returncode, errors), (0, b''))
                    self.assertEqual(lines[0]['node_id'], 'pi-test')
                    self.assertEqual(lines[1]['mode'], 'simulation')
                    self.assertGreater(datetime.fromisoformat(lines[1]['timestamp']),
                                       datetime.fromisoformat(lines[0]['timestamp']))
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
