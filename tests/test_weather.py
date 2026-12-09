"""NP-16 regressions through the v1 API, with persisted samples and a fixture provider."""
import io
import json
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

from naturepath.api import create_app
from naturepath.classification import IndexConfig, classify, load_calibration_profile
from naturepath.collector import SIMULATION_DOMAINS
from naturepath.hardware import Hardware, SimulatedHardware
from naturepath.sample import level_reference, make_sample
from naturepath.storage import Database, Retention, persist
from naturepath.weather import WeatherCache, fetch_current

PROFILE = Path('docs/examples/simulation-profile.json')


class WeatherTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Database(Path(directory.name) / 'weather.db', 'simulation')
        self.epoch = 1800000000
        self.payload = {
            'current': {'time': self.epoch, 'temperature_2m': -2, 'relative_humidity_2m': 80},
            'current_units': {'time': 'unixtime', 'temperature_2m': '°C', 'relative_humidity_2m': '%'},
        }
        self.fetch = Mock(return_value=self.payload)
        with patch.dict(os.environ, {'NATUREPATH_LATITUDE': '43', 'NATUREPATH_LONGITUDE': '-3',
                                     'NATUREPATH_WEATHER_REFRESH_S': '900',
                                     'NATUREPATH_WEATHER_TIMEOUT_S': '3'}, clear=True):
            self.weather = WeatherCache(self.clock, self.fetch, lambda: self.epoch)
        self.api = create_app(self.db, self.clock, self.weather).test_client()

    def clock(self):
        return datetime.fromtimestamp(self.epoch, timezone.utc)

    def save(self, env):
        raw = SimulatedHardware().read()
        for reading in raw.values():
            reading['measured_at'] = self.epoch
        if env is None:
            del raw['environment']
        else:
            raw['environment'].update(env)
        config = IndexConfig(adc_domains=SIMULATION_DOMAINS)
        sample = make_sample(raw, node_id='test', now=self.epoch, mode='simulation', interval=5,
                             reference=level_reference(PROFILE, 'simulation'))
        index = classify(sample, load_calibration_profile(PROFILE),
                         evaluated_at=self.clock().isoformat(), config=config)
        persist(self.db, sample, index, Retention(), now=self.epoch)

    def get(self, route='environment'):
        response = self.api.get('/api/v1/' + route)
        self.assertEqual(response.status_code, 200)
        return response.json

    def settled(self):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            data = self.get()
            if data['weather_status'] != 'pending':
                return data
            time.sleep(.005)
        self.fail('Provider did not finish')

    def test_local_then_stale_cache_expiration_failure_and_recovery(self):
        self.save({})
        self.assertEqual(self.get()['weather_status'], 'not_needed')
        self.fetch.assert_not_called()
        self.epoch += 11
        routes = ['history', 'status', 'measurements', 'trail/summary']
        before = [self.get(route) for route in routes]
        data = self.settled()
        self.assertEqual(data['local_quality'], 'stale')
        self.assertEqual(data['measurements']['temperature_c'],
                         dict(value=-2, unit='°C', source='open_meteo', fresh=True,
                              fallback=True, observed_at='2027-01-15T08:00:00+00:00'))
        self.assertEqual(before, [self.get(route) for route in routes])
        self.epoch += 888
        self.assertEqual(self.get()['measurements']['humidity_pct']['value'], 80)
        self.fetch.assert_called_once_with((43, -3), 3)
        self.epoch += 1
        self.fetch.side_effect = TimeoutError()
        data = self.settled()
        self.assertEqual(data['weather_status'], 'failed')
        self.assertIsNone(data['measurements']['temperature_c']['value'])
        self.get()
        self.assertEqual(self.fetch.call_count, 2)
        self.epoch += 5
        self.fetch.side_effect = URLError('offline')
        self.assertEqual(self.settled()['weather_status'], 'failed')
        self.assertEqual(self.fetch.call_count, 3)
        self.epoch += 10
        self.save({})
        self.assertEqual(self.get()['weather_status'], 'not_needed')
        self.assertEqual(self.fetch.call_count, 3)

    def test_partial_dht_keeps_either_valid_sibling(self):
        for temperature, humidity, local in [(None, 42, 'humidity_pct'), (21, 101, 'temperature_c')]:
            device = Hardware.__new__(Hardware)
            device.env_last = -float('inf')
            device.dht = SimpleNamespace(temperature=temperature, humidity=humidity)
            raw = device._environment()
            self.save({**raw, 'measured_at': self.epoch})
            data = self.settled()
            self.assertEqual(data['local_quality'], 'invalid')
            self.assertEqual(data['local_error'], raw['error'])
            self.assertEqual(data['measurements'][local]['source'], 'local')
            other = 'humidity_pct' if local == 'temperature_c' else 'temperature_c'
            self.assertTrue(data['measurements'][other]['fallback'])
            self.assertIsNone(self.get('measurements/environment')['reading']['values'][other])
            self.epoch += 1
        self.fetch.assert_called_once()

    def test_missing_sensor_and_slow_provider_do_not_block_or_override_recovery(self):
        self.save(None)
        release = threading.Event()
        self.addCleanup(release.set)
        self.fetch.side_effect = lambda *_: self.payload if release.wait(5) else {}
        for _ in range(3):
            self.assertEqual(self.get()['weather_status'], 'pending')
        self.epoch += 1
        self.save({})
        self.assertEqual(self.get()['measurements']['temperature_c']['source'], 'local')
        release.set()
        self.fetch.assert_called_once()

    def test_invalid_weather_time_units_values_and_offline_configuration(self):
        self.save(dict(ok=False, error='DHT timeout'))
        self.payload['current']['time'] -= 901
        self.assertEqual(self.settled()['weather_status'], 'failed')
        self.epoch += 5
        self.payload['current']['time'] = self.epoch + 1
        self.assertEqual(self.settled()['weather_status'], 'failed')
        self.epoch += 10
        self.payload['current_units']['temperature_2m'] = '°F'
        data = self.settled()['measurements']
        self.assertFalse(data['temperature_c']['fresh'])
        self.assertTrue(data['humidity_pct']['fresh'])
        self.epoch += 900
        self.payload['current']['time'] = self.epoch
        self.payload['current']['relative_humidity_2m'] = 105
        self.assertEqual(self.settled()['weather_status'], 'failed')
        with patch.dict(os.environ, {}, clear=True):
            self.api = create_app(self.db, self.clock).test_client()
        self.assertEqual(self.get()['weather_status'], 'unconfigured')
        self.assertEqual(self.api.get('/api/v1/environment?limit=1').status_code, 400)

    def test_provider_request(self):
        with patch('naturepath.weather.urlopen', return_value=io.BytesIO(json.dumps(self.payload).encode())) as open_url:
            self.assertEqual(fetch_current((43, -3), 2), self.payload)
        url = urlsplit(open_url.call_args.args[0])
        self.assertEqual((url.scheme, url.netloc, url.path), ('https', 'api.open-meteo.com', '/v1/forecast'))
        self.assertEqual(parse_qs(url.query), dict(latitude=['43'], longitude=['-3'],
                         current=['temperature_2m,relative_humidity_2m'], timeformat=['unixtime']))
        self.assertEqual(open_url.call_args.kwargs, {'timeout': 2})
