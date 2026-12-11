"""NP-10 persistence, read contracts and station failure recovery, without GPIO."""
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from naturepath import acquisition, collector
from naturepath.api import create_app
from naturepath.classification import IndexConfig, classify, load_calibration_profile
from naturepath.hardware import SimulatedHardware
from naturepath.sample import level_reference, make_sample
from naturepath.storage import Database, Retention, connection, cycles, persist


PROFILE = Path('docs/examples/simulation-profile.json')
ROOT = '/api/v1/'


class StationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Database(Path(tmp.name) / 'db.sqlite', 'simulation')
        self.now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.api = create_app(self.db, lambda: self.now).test_client()
        self.profile = load_calibration_profile(PROFILE)
        self.config = IndexConfig(adc_domains=collector.SIMULATION_DOMAINS)

    def cycle(self, seconds=0, node='pi', bad=False, reading_age=0):
        now = self.now + timedelta(seconds=seconds)
        raw = SimulatedHardware().read()
        for reading in raw.values():
            reading['measured_at'] = now.timestamp() - reading_age
        if bad:
            del raw['water']
            raw['moisture'] = dict(ok=False, error='ADC timeout')
        sample = make_sample(raw, node_id=node, now=now.timestamp(), mode='simulation',
                             interval=self.config.acquisition_interval_s,
                             reference=level_reference(PROFILE, 'simulation'))
        return sample, classify(sample, self.profile, evaluated_at=now.isoformat(), config=self.config)

    def save(self, seconds=0, retention=Retention(), **kwargs):
        return persist(self.db, *self.cycle(seconds, **kwargs), retention, now=self.now.timestamp())

    def get(self, route):
        return self.api.get(ROOT + route)

    def test_roundtrip_extensible_and_stable(self):
        sample, result = self.cycle()
        sample['sensors']['new_sensor'] = dict(sample['sensors']['button'])
        key = persist(self.db, sample, result, Retention(), now=self.now.timestamp())
        cycle = cycles(Database(self.db.path, 'simulation'))[0]
        self.assertEqual(cycle['sample'], dict(sample, sample_id=key))
        self.assertEqual(cycle['classification'], dict(result, sample_id=key, classification_id=key))
        with connection(self.db) as c:
            self.assertEqual(c.execute('pragma journal_mode').fetchone()[0], 'wal')
            self.assertEqual(c.execute('pragma user_version').fetchone()[0], 3)
            self.assertEqual(c.execute('select count(*) from readings').fetchone()[0], 6)
            with self.assertRaises(sqlite3.OperationalError):
                c.execute('DELETE FROM samples')

    def test_transaction_rolls_back_after_readings(self):
        key = self.save()
        sample, result = self.cycle(1)
        result['state'] = 'incorrect'
        with self.assertRaises(sqlite3.IntegrityError):
            persist(self.db, sample, result, Retention())
        with connection(self.db) as c:
            self.assertEqual(c.execute('select id from samples').fetchall()[0][0], key)
            for table, count in [('samples', 1), ('readings', 5), ('classifications', 1)]:
                self.assertEqual(c.execute(f'select count(*) from {table}').fetchone()[0], count)

    def test_mode_isolation_even_with_explicit_shared_path(self):
        with patch.dict(os.environ, {}, clear=True):
            hardware = Database.from_env()
            os.environ['NATUREPATH_MODE'] = 'simulation'
            self.assertNotEqual(hardware.path, Database.from_env().path)
        self.save()
        wrong = Database(self.db.path, 'hardware')
        self.assertEqual(create_app(wrong).test_client().get(ROOT + 'status').status_code, 503)
        with self.assertRaises(sqlite3.DatabaseError), connection(wrong, write=True):
            pass
        sample, result = self.cycle()
        result['mode'] = 'hardware'
        with self.assertRaises(ValueError):
            persist(self.db, sample, result, Retention())

    def test_cold_database_failure_recovers_on_next_cycle(self):
        blocked = self.db.path.parent / 'blocked'
        blocked.touch()
        db = Database(blocked / 'station.db', 'simulation')
        writer = collector.cycle_writer(db, Retention())
        self.now = datetime.now(timezone.utc)
        sample, result = self.cycle()
        with self.assertLogs(level='ERROR'):
            writer(sample, result)
        self.assertEqual(create_app(db).test_client().get(ROOT + 'status').status_code, 503)
        blocked.rename(blocked.with_suffix('.original'))
        recovered, classification = self.cycle(1)
        writer(recovered, classification)
        rows = cycles(db, limit=5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['sample']['timestamp'], recovered['timestamp'])

    def test_unsupported_schema_rejected_and_preserved(self):
        self.save()
        with closing(sqlite3.connect(self.db.path)) as conn:
            conn.execute('PRAGMA user_version=9')
        self.assertEqual(self.get('history').status_code, 503)
        with self.assertRaisesRegex(sqlite3.DatabaseError, 'Unsupported'):
            self.save(1)
        with closing(sqlite3.connect(self.db.path)) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 9)
            self.assertEqual(conn.execute('select count(*) from samples').fetchone()[0], 1)

    def test_retention_and_cascades(self):
        pinned = self.save(-70)
        with connection(self.db, write=True) as c:
            c.execute('update samples set retained=1 where id=?', (pinned,))
        self.save(-50)
        boundary = self.save(-10, Retention(10, 10))
        self.assertEqual([x['sample']['sample_id'] for x in cycles(self.db, limit=10)], [boundary, pinned])
        self.save(-5)
        newest = self.save(-1)
        current = self.save(0, Retention(8, 2))
        self.assertEqual([x['sample']['sample_id'] for x in cycles(self.db, limit=10)],
                         [current, newest, pinned])
        with connection(self.db) as c:
            self.assertEqual(c.execute('pragma foreign_key_check').fetchall(), [])
            self.assertEqual(c.execute('select count(*) from readings').fetchone()[0], 15)
            self.assertEqual(c.execute('select count(*) from classifications').fetchone()[0], 3)

    def test_empty_inaccessible_and_http_errors(self):
        response = self.get('status')
        self.assertEqual((response.status_code, response.json['error']['code']), (503, 'database_unavailable'))
        self.assertFalse(self.db.path.exists())
        with connection(self.db, write=True):
            pass
        for route in ['status', 'measurements', 'measurements/button']:
            response = self.get(route)
            self.assertEqual((response.status_code, response.json['error']['code']), (404, 'no_samples'))
        self.assertEqual(self.get('history').json, dict(mode='simulation', cycles=[]))
        self.assertEqual(self.get('unknown').json['error']['code'], 'not_found')
        self.assertEqual(self.api.post(ROOT + 'status').status_code, 405)

    def test_latest_readings_status_deadline_and_last_known(self):
        key = self.save()
        result = self.get('status').json
        self.assertEqual((result['state'], result['score'], result['stale']), ('good', 1, False))
        self.assertEqual(result['current']['classification_id'], key)
        self.now += timedelta(seconds=10)
        self.assertFalse(self.get('status').json['stale'])
        self.now += timedelta(microseconds=1)
        response = self.get('status').json
        self.assertEqual((response['state'], response['score'], response['current']), ('unavailable', None, None))
        self.assertTrue(response['stale'])
        self.assertEqual(response['last_known'], result['current'])
        reading = self.get('measurements/water').json
        self.assertTrue(reading['reading']['stale_now'])
        self.assertEqual(reading['reading']['quality'], 'fresh')
        self.assertEqual(reading['reading'], self.get('measurements').json['sensors']['water'])
        self.assertEqual(self.get('measurements/nope').status_code, 404)

    def test_invalid_missing_latest_never_backfilled(self):
        self.save(-1)
        key = self.save(bad=True)
        for sensor, quality in [('water', 'missing'), ('moisture', 'invalid')]:
            data = self.get('measurements/' + sensor).json
            self.assertEqual(data['sample_id'], key)
            self.assertEqual(data['reading']['quality'], quality)
            self.assertIsNone(data['reading']['values']['raw'])
        status = self.get('status').json
        self.assertEqual(status['state'], 'unavailable')
        self.assertFalse(status['stale'])
        self.assertIsNone(status['current']['valid_until'])

    def test_unavailable_cycle_expires_two_intervals_after_acquisition(self):
        self.config = IndexConfig(acquisition_interval_s=1.5, adc_domains=collector.SIMULATION_DOMAINS)
        self.save(-1)
        sample, _ = self.cycle(bad=True)
        self.now += timedelta(seconds=1)
        result = classify(sample, self.profile, evaluated_at=self.now.isoformat(), config=self.config)
        key = persist(self.db, sample, result, Retention(), now=self.now.timestamp())
        original = dict(result, sample_id=key, classification_id=key)
        self.assertIsNone(original['valid_until'])
        self.now += timedelta(seconds=2)
        status = self.get('status').json
        self.assertFalse(status['stale'])
        self.assertEqual(status['current'], original)
        self.assertIsNone(status['last_known'])
        self.now += timedelta(microseconds=1)
        self.assertEqual(self.get('status').json, dict(mode='simulation', state='unavailable',
                         score=None, stale=True, current=None, last_known=original))

    def test_valid_classification_expires_before_acquisition_becomes_stale(self):
        self.save(reading_age=2)
        original = self.get('status').json['current']
        self.assertEqual(original['state'], 'good')
        self.now += timedelta(seconds=8, microseconds=1)
        self.assertEqual(self.get('status').json['last_known'], original)

    def test_history_filters_bounds_ordering_and_ties(self):
        for i in range(101):
            self.save(-i, node='other' if i else 'pi')
        tie = self.save()
        history = self.get('history').json['cycles']
        self.assertEqual(len(history), 100)
        ids = [(x['sample']['timestamp'], x['sample']['sample_id']) for x in history]
        self.assertEqual(ids, sorted(ids, reverse=True))
        self.assertIn(tie, [key for _, key in ids[:2]])
        params = dict(start=self.now.isoformat(), end=self.now.isoformat(),
                      condition='good', sensor='button', node='pi', limit='500')
        filtered = self.api.get(ROOT + 'history', query_string=params).json['cycles']
        self.assertEqual(filtered, history[:2])
        for filter_ in ['condition=poor', 'sensor=nope', 'node=absent']:
            self.assertEqual(self.get('history?' + filter_).json['cycles'], [])
        self.assertEqual(len(self.get('history?limit=1').json['cycles']), 1)
        for query in ['limit=501', 'limit=0', 'limit=-2', 'limit=1.2', 'offset=1',
                      'condition=ok', 'start=tomorrow', 'end=2020-01-01', 'node=',
                      'limit=2&limit=1', 'start=2021-01-01T00:00Z&end=2020-01-01T00:00Z']:
            with self.subTest(query=query):
                r = self.get('history?' + query)
                self.assertEqual((r.status_code, r.json['error']['code']), (400, 'invalid_query'))
        self.assertEqual(self.get('measurements?node=x').status_code, 400)

    def test_wal_read_snapshot_during_write(self):
        key = self.save()
        with connection(self.db) as reader, ThreadPoolExecutor(max_workers=1) as pool:
            self.assertEqual(reader.execute('select count(*) from samples').fetchone()[0], 1)
            later = pool.submit(self.save, 1).result(timeout=3)
            self.assertEqual(reader.execute('select id from samples').fetchone()[0], key)
        self.assertEqual(self.get('measurements').json['sample_id'], later)

    def test_dashboard_snapshot_pairs_status_and_environment_with_measurements(self):
        self.save()
        previous = self.get('status').json['current']['sample_id']
        latest = self.save(1)
        self.now += timedelta(seconds=1)
        path = 'measurements?include=snapshot'
        snapshot = self.get(path).json
        self.assertEqual(datetime.fromisoformat(snapshot['snapshot_at']), self.now)
        self.assertNotEqual(latest, previous)
        self.assertEqual(snapshot['sample_id'], latest)
        self.assertEqual(snapshot['classification_status']['current']['sample_id'], latest)
        self.assertEqual(snapshot['environment']['sample_id'], latest)
        self.assertNotIn('environment', self.get('measurements').json)
        self.now += timedelta(seconds=11)
        expired = self.get(path).json['classification_status']
        self.assertIsNone(expired['current'])
        self.assertEqual(expired['last_known']['sample_id'], latest)
        self.assertEqual(self.get(path + '&include=snapshot').status_code, 400)

    def test_monitor_failure_preserves_classification_feedback_and_both_outputs(self):
        self.now = datetime.now(timezone.utc) - timedelta(seconds=2)
        monitor = Mock()
        monitor.record_collector_heartbeat.side_effect = OSError('heartbeat unavailable')
        feedback, emitted, published = Mock(), [], []
        save = collector.cycle_writer(self.db, Retention(), published.append, monitor)
        consume = acquisition.visitor_emit(feedback, self.profile, self.config, emitted.append, save)
        samples = [self.cycle(seconds)[0] for seconds in (0, 1)]
        with self.assertLogs(level='WARNING'):
            for sample in samples:
                consume(sample)
        self.assertEqual(emitted, samples)
        self.assertEqual(cycles(self.db, limit=2), published[::-1])
        self.assertEqual(monitor.record_collector_heartbeat.call_count, 2)
        self.assertEqual(feedback.update_condition.call_count, 2)
        for call, cycle in zip(feedback.update_condition.call_args_list, published):
            self.assertEqual(call.args, (cycle['classification']['state'],))
            self.assertIsNotNone(call.kwargs['valid_until'])

    def test_startup_outputs_and_recovery_with_database_locked(self):
        self.now = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.save(-1)
        device = SimulatedHardware()
        observed = []
        def exercise(device, lock, stop, emit, **kwargs):
            observed.append(device.lcd_lines[0].strip())
            with closing(sqlite3.connect(self.db.path)) as blocker:
                blocker.execute('BEGIN IMMEDIATE')
                with self.assertLogs(level='ERROR') as log:
                    emit(self.cycle()[0])
                self.assertIn('persistence failed', log.output[0])
                observed.append(device.lcd_lines[0].strip())
                self.assertEqual(len(cycles(self.db, limit=10)), 1)
            emit(self.cycle()[0])
        with patch.dict(os.environ, NATUREPATH_MODE='simulation', NATUREPATH_DB_PATH=str(self.db.path)), \
                patch.object(acquisition, 'SimulatedHardware', return_value=device), \
                patch.object(acquisition, 'collect', side_effect=exercise):
            self.assertEqual(collector.main([]), 0)
        self.assertEqual(observed, ['', ''])
        self.assertEqual(len(cycles(self.db, limit=10)), 2)
