"""Known v1 cycles and mode-bound SQLite windows, independent of today's clock."""
import json
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

from naturepath.analytics import compute_window_analytics
from naturepath.api import create_app
from naturepath.storage import Database, Retention, connection, persist


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(Path('docs/evidence/np-17/subscriber-cycle.json').read_text())
        self.base = datetime.fromisoformat(self.fixture['sample']['timestamp'])

    def cycle(self, seconds):
        cycle = deepcopy(self.fixture)
        sample = cycle['sample']
        ts = (self.base + timedelta(seconds=seconds)).isoformat()
        sample['timestamp'] = ts
        sample.pop('sample_id')
        classification = cycle['classification']
        classification['sample_timestamp'] = ts
        del classification['classification_id'], classification['sample_id']
        for reading in sample['sensors'].values():
            reading['measured_at'] = ts
        return cycle

    def test_numeric_and_categorical_statistics(self):
        window = [self.cycle(i) for i in range(4)]
        for cycle, value, state, water in zip(window, (100, 110, 150, 200),
                ('good', 'poor', 'poor', 'unavailable'), ('DETECTED', 'NOT_DETECTED', 'NOT_DETECTED', None)):
            sensors = cycle['sample']['sensors']
            sensors['moisture']['values']['raw'] = value
            factors = cycle['classification']['factors']
            cycle['classification']['state'] = state
            factors['surface_water'] = dict(condition=water) if water else None
            factors['inclination']['calibrated_tilt_deg'] = value / 10
        result = compute_window_analytics(window, mode='simulation')
        self.assertEqual(result['window_status'], 'partial')
        self.assertEqual(result['time_range']['duration_seconds'], 3)
        metrics = result['metrics']
        soil = metrics['soil_moisture_raw']
        self.assertEqual([soil[k] for k in ('mean', 'median', 'min', 'max', 'unit', 'valid_count')],
                         [140, 130, 100, 200, 'count', 4])
        self.assertEqual(result['ltci']['distribution'], dict(good=1, caution=0, poor=2, unavailable=1))
        self.assertEqual(result['surface_water'], dict(valid_count=3, excluded_count=1, detected_count=1,
                                                       detected_percent=33.33, unit='%'))
        tilt = metrics['calibrated_inclination']
        self.assertEqual((tilt['mean'], tilt['max']), (14, 20))
        self.assertEqual(metrics['ambient_temperature']['mean'], 22)
        self.assertEqual(metrics['ambient_humidity']['mean'], 55)

    def test_quality_units_and_partial_dht_at_acquisition(self):
        window = [self.cycle(i) for i in range(8)]
        sensors = [c['sample']['sensors'] for c in window]
        del sensors[0]['moisture']
        sensors[1]['moisture']['valid'] = False
        sensors[2]['moisture']['quality'] = 'stale'
        sensors[3]['moisture']['units']['raw'] = 'mV'
        for i, bad in enumerate((float('inf'), float('nan'), True), start=4):
            sensors[i]['moisture']['values']['raw'] = bad
        sensors[7]['moisture']['measured_at'] = self.base.isoformat()
        sensors[0]['environment'].update(valid=False, quality='invalid')
        sensors[0]['environment']['values']['humidity_pct'] = None
        sensors[1]['environment']['units']['temperature_c'] = '°F'
        sensors[2]['environment']['quality'] = 'missing'
        result = compute_window_analytics(window, mode='simulation')
        soil = result['metrics']['soil_moisture_raw']
        self.assertEqual((soil['valid_count'], soil['excluded_count'], soil['status']), (0, 8, 'no_valid_values'))
        self.assertTrue(all(soil[key] is None for key in ('mean', 'median', 'min', 'max')))
        self.assertEqual(result['metrics']['ambient_temperature']['valid_count'], 6)
        self.assertEqual(result['metrics']['ambient_humidity']['valid_count'], 6)
        self.assertTrue(all(point['soil_moisture_raw'] is None for point in result['series']))
        self.assertEqual(result['series'][0]['ambient_temperature'], 22)
        self.assertIsNone(result['series'][0]['ambient_humidity'])
        self.assertIsNone(result['series'][1]['ambient_temperature'])
        window[-1]['sample']['mode'] = 'hardware'
        with self.assertRaises(ValueError):
            compute_window_analytics(window, mode='simulation')

    def test_bounded_sqlite_windows_and_query_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / 'sim.db', 'simulation')
            client = create_app(db).test_client()
            url = '/api/v1/analytics'
            self.assertEqual(client.get(url).status_code, 503)
            with connection(db, write=True):
                pass
            empty = client.get(url).json
            self.assertEqual(empty['window_status'], 'empty')
            self.assertTrue(all(v is None for v in empty['time_range'].values()))
            self.assertIsNone(empty['surface_water']['detected_percent'])
            for query in ('limit=0', 'limit=101', 'limit=-1', 'limit=1.5', 'limit=', 'limit=1&limit=2', 'mode=hardware'):
                with self.subTest(query=query):
                    response = client.get(url + '?' + query)
                    self.assertEqual((response.status_code, response.json['error']['code']), (400, 'invalid_query'))
            for i in range(101):
                cycle = self.cycle(i)
                soil = cycle['sample']['sensors']['moisture']
                soil['values']['raw'] = i
                soil['valid'] = i < 100
                persist(db, cycle['sample'], cycle['classification'], Retention(), now=self.base.timestamp())
                if i == 99:
                    full = client.get(url).json
                    self.assertEqual((full['window_status'], full['cycle_count']), ('full', 100))
            result = client.get(url).json
            series = result['series']
            self.assertEqual(len(series), result['cycle_count'])
            self.assertIsNone(series[0]['soil_moisture_raw'])
            self.assertEqual(series[1]['soil_moisture_raw'], 99)
            self.assertEqual(series[-1]['timestamp'], result['time_range']['start'])
            self.assertEqual(series[0]['timestamp'], result['time_range']['end'])
            self.assertEqual(result['metrics']['soil_moisture_raw']['mean'], 50)
            self.assertEqual(result['metrics']['soil_moisture_raw']['valid_count'], 99)
            self.assertEqual(result['time_range'], dict(start=(self.base + timedelta(seconds=1)).isoformat(),
                             end=(self.base + timedelta(seconds=100)).isoformat(), duration_seconds=99))
            self.assertIsNone(client.get(url + '?limit=1').json['metrics']['soil_moisture_raw']['mean'])
            wrong = create_app(Database(db.path, 'hardware')).test_client()
            self.assertEqual(wrong.get(url).status_code, 503)
