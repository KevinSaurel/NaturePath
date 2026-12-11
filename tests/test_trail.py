"""One physical identity, five logical points, fixed clocks and simulated sensors."""
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from naturepath import acquisition, collector
from naturepath.api import create_app
from naturepath.classification import IndexConfig, classify, load_calibration_profile
from naturepath.feedback import VisitorFeedbackController
from naturepath.hardware import SimulatedHardware
from naturepath.sample import make_sample, level_reference
from naturepath.storage import Database, Retention, connection, cycles, persist
from naturepath.trail import trail_summary


BASE = '/api/v1/trail'
PROFILE = Path('docs/examples/simulation-profile.json')


class TrailTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Database(Path(tmp.name) / 'station.db', 'simulation')
        self.now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.api = create_app(self.db, lambda: self.now).test_client()
        self.hw = SimulatedHardware()
        with connection(self.db, write=True):
            pass

    def save(self, score=1, mutate=None, retention=Retention()):
        soil, angle = [(900, 0), (1800, 0), (2700, 0), (2700, 5), (2700, 8)][score]
        self.hw.levels.update(moisture=soil, angle=angle)
        with patch('naturepath.hardware.random.uniform', return_value=0):
            readings = self.hw.read()
        for reading in readings.values():
            reading['measured_at'] = self.now.timestamp()
        sample = make_sample(readings, node_id='single-pi', mode='simulation',
                             now=self.now.timestamp(), interval=5,
                             reference=level_reference(PROFILE, 'simulation'))
        result = classify(sample, load_calibration_profile(PROFILE), evaluated_at=self.now.isoformat(),
                          config=IndexConfig(adc_domains=collector.SIMULATION_DOMAINS))
        self.assertEqual(result['score'], score)
        if mutate:
            mutate(result)
        return persist(self.db, sample, result, retention, now=self.now.timestamp())

    def put(self, point, sample):
        return self.api.put(f'{BASE}/points/{point}/capture', json={'sample_id': sample})

    def points(self):
        return self.api.get(BASE + '/points').json['points']

    def summary(self):
        return self.api.get(BASE + '/summary').json

    def reset(self):
        return self.api.post(BASE + '/reset')

    def test_empty_partial_and_first_distances(self):
        points = self.points()
        self.assertEqual(len(points), 5)
        self.assertTrue(all(p['capture'] is None for p in points))
        self.assertEqual([p['distance_m'] for p in points], [0, 150, 310, 480, 650])
        summary = self.summary()
        self.assertEqual(summary, dict(mode='simulation', context='recorded_demo', score=None, state='unavailable',
                         recorded_count=0, total_count=5, worst_known_score=None,
                         distribution=dict(good=0, poor=0, caution=0, unknown=5),
                         first_poor=None, first_caution=None, first_unknown=dict(point_id='entrance', distance_m=0)))
        self.put('ridge', self.save(2))
        summary = self.put('meadow', self.save(2)).json
        self.assertEqual((summary['score'], summary['state'], summary['worst_known_score']), (None, 'unavailable', 2))
        self.assertEqual(summary['first_caution'], dict(point_id='meadow', distance_m=150))
        self.put('lookout', self.save(4))
        summary = self.put('entrance', self.save(3)).json
        self.assertEqual(summary['first_poor'], dict(point_id='entrance', distance_m=0))
        self.assertEqual(summary['first_unknown'], dict(point_id='stream', distance_m=310))
        self.assertEqual(summary['distribution'], dict(good=0, caution=2, poor=2, unknown=1))
        self.assertEqual((summary['score'], summary['state'], summary['worst_known_score']), (None, 'poor', 4))

    def test_full_max_and_replacement_all_mappings(self):
        for p in self.points():
            self.put(p['point_id'], self.save(0))
        for score, state in zip((4, 3, 2, 1, 0), ('poor', 'poor', 'caution', 'good', 'good')):
            sample = self.save(score)
            response = self.put('stream', sample)
            self.assertEqual(response.status_code, 200)
            result = response.json
            self.assertEqual((result['score'], result['state'], result['recorded_count']), (score, state, 5))
            self.assertIsNone(result['first_unknown'])
            self.assertEqual(result, self.summary())
            self.assertEqual(self.points()[2]['capture']['sample']['sample_id'], sample)

    def test_request_validation_and_rejections_preserve_capture(self):
        url = BASE + '/points/entrance/capture'
        for body in ({}, {'sample_id': 3}, {'sample_id': ' '}, {'sample_id': 'a', 'state': 'poor'}, []):
            self.assertEqual(self.api.put(url, json=body).json['error']['code'], 'invalid_request')
        for path, method in ((url, 'PUT'), (BASE+'/reset', 'POST'), (BASE+'/points', 'GET'), (BASE+'/summary', 'GET')):
            self.assertEqual(self.api.open(path+'?x=1', method=method).json['error']['code'], 'invalid_query')
        self.assertEqual(self.api.post(BASE+'/reset', json={}).status_code, 400)
        key = self.save()
        self.assertEqual(self.put('absent', key).json['error']['code'], 'point_not_found')
        self.put('entrance', key)
        for mutate, error in [
                (lambda r: r.update(state='unavailable', score=None, valid_until=None), 'sample_unavailable'),
                (lambda r: r.update(score=True), 'invalid_sample'),
                (lambda r: r.update(state='poor'), 'invalid_sample'),
                (lambda r: r.update(algorithm_version='ltci-v1.1'), 'invalid_sample'),
                (lambda r: r['calibration_profile'].update(mode='hardware'), 'invalid_sample'),
                (lambda r: r['data_quality'].update(mandatory_valid=False), 'invalid_sample'),
                (lambda r: r.update(valid_until=None), 'invalid_sample'),
                (lambda r: r.update(valid_until='2026-12-01T10:00:00'), 'invalid_sample')]:
            response = self.put('entrance', self.save(mutate=mutate))
            self.assertEqual((response.status_code, response.json['error']['code']), (409, error))
        response = self.put('entrance', 'absent')
        self.assertEqual((response.status_code, response.json['error']['code']), (404, 'sample_not_found'))
        self.now += timedelta(seconds=10)
        self.assertEqual(self.put('entrance', key).status_code, 200)
        self.now += timedelta(microseconds=1)
        self.save(4)
        self.assertEqual(self.put('entrance', key).json['error']['code'], 'sample_expired')
        original = next(c for c in cycles(self.db, limit=30) if c['sample']['sample_id'] == key)
        self.assertEqual(self.points()[0]['capture'], dict(original, captured_at=original['sample']['timestamp']))
        self.assertEqual(self.points()[0]['capture']['sample']['sample_id'], key)

    def test_retention_conflict_existing_pin_restart_and_reset(self):
        key = self.save()
        pinned = self.save()
        with connection(self.db, write=True) as conn:
            conn.execute('UPDATE samples SET retained=1 WHERE id=?', (pinned,))
        self.assertEqual(self.put('entrance', key).status_code, 200)
        self.assertEqual(self.put('stream', pinned).status_code, 200)
        before = self.points()
        conflict = self.put('entrance', pinned)
        self.assertEqual((conflict.status_code, conflict.json['error']['code']), (409, 'sample_already_assigned'))
        self.assertEqual(self.points(), before)
        with connection(self.db, write=True) as conn, self.assertRaises(sqlite3.IntegrityError):
            conn.execute('UPDATE trail_captures SET sample_id=? WHERE point_id=?', (pinned, 'entrance'))
        with connection(self.db, write=True) as conn, self.assertRaises(sqlite3.IntegrityError):
            conn.execute('DELETE FROM samples WHERE id=?', (key,))
        self.now += timedelta(days=2)
        self.save(retention=Retention(1, 1))
        ids = lambda: {c['sample']['sample_id'] for c in cycles(self.db, limit=20)}
        self.assertIn(key, ids())
        restarted = create_app(Database(self.db.path, 'simulation')).test_client()
        self.assertEqual(restarted.get(BASE+'/points').json['points'], self.points())
        before = ids()
        reset = self.reset().json
        self.assertEqual((reset['context'], reset['recorded_count']), ('recorded_demo', 0))
        self.assertEqual(ids(), before)
        self.save(retention=Retention(1, 1))
        self.assertNotIn(key, ids())
        self.assertIn(pinned, ids())

    def test_legacy_migration_preserves_cycles_and_mode(self):
        key = self.save()
        before = cycles(self.db)
        # Reconstruct NP-10 on disk: identical four tables, no demo associations.
        with connection(self.db, write=True) as conn:
            conn.execute('DROP TABLE trail_captures')
            conn.execute('PRAGMA user_version=1')
        wrong = create_app(Database(self.db.path, 'hardware')).test_client()
        self.assertEqual(wrong.post(BASE+'/reset').status_code, 503)
        self.assertEqual(wrong.get(BASE+'/summary').status_code, 503)
        with connection(self.db) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 1)
        self.assertEqual(self.summary()['recorded_count'], 0)
        self.assertEqual(self.put('stream', key).status_code, 200)
        with connection(self.db) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.assertEqual(cycles(self.db), before)

    def test_confirmation_time_retries_replacement_and_reassignment(self):
        first, second = self.save(), self.save(3)
        original = self.now
        self.now += timedelta(seconds=2)
        self.assertEqual(self.put('entrance', first).status_code, 200)
        capture = self.points()[0]['capture']
        self.assertEqual(capture['captured_at'], self.now.isoformat())
        self.assertEqual(capture['classification']['evaluated_at'], original.isoformat())
        self.assertEqual(capture['classification']['sample_timestamp'], original.isoformat())
        self.assertEqual(capture['classification']['valid_until'], (original + timedelta(seconds=10)).isoformat())
        self.now += timedelta(seconds=2)
        self.assertEqual(self.put('entrance', first).status_code, 200)
        self.assertEqual(self.points()[0]['capture'], capture)
        self.assertEqual(self.put('entrance', second).status_code, 200)
        self.assertEqual(self.points()[0]['capture']['captured_at'], self.now.isoformat())
        self.assertEqual(self.put('ridge', first).json['recorded_count'], 2)

    def test_v2_migration_excludes_ambiguous_points_and_keeps_history(self):
        unique, shared, pre_pinned = self.save(), self.save(3), self.save(4)
        before = cycles(self.db, limit=5)
        with connection(self.db, write=True) as conn:
            conn.execute('DROP TABLE trail_captures')
            conn.execute("""CREATE TABLE trail_captures (
                point_id TEXT PRIMARY KEY NOT NULL,
                sample_id TEXT NOT NULL REFERENCES samples(id) ON DELETE RESTRICT,
                previously_retained INTEGER NOT NULL CHECK(previously_retained IN (0,1)))""")
            conn.executemany('INSERT INTO trail_captures VALUES (?,?,?)',
                             [('entrance', unique, 0), ('meadow', shared, 0), ('ridge', shared, 0),
                              ('stream', pre_pinned, 1), ('lookout', pre_pinned, 1)])
            conn.execute('UPDATE samples SET retained=1')
            conn.execute('PRAGMA user_version=2')
        points = self.points()
        self.assertIsNone(points[0]['capture']['captured_at'])
        self.assertTrue(all(p['capture'] is None for p in points[1:]))
        self.assertEqual(self.summary()['recorded_count'], 1)
        self.assertEqual(self.put('ridge', 'absent').status_code, 404)
        with connection(self.db) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 2)
            self.assertEqual(conn.execute('SELECT count(*) FROM trail_captures').fetchone()[0], 5)
        with connection(self.db, write=True) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], 3)
            self.assertEqual(dict(conn.execute('SELECT id,retained FROM samples')),
                             {unique: 1, shared: 0, pre_pinned: 1})
        self.assertEqual(self.points(), points)
        self.assertEqual(cycles(self.db, limit=5), before)
        self.now += timedelta(seconds=3)
        self.assertEqual(self.put('entrance', unique).status_code, 200)
        self.assertEqual(self.points()[0]['capture']['captured_at'], self.now.isoformat())

    def test_atomic_capture_snapshot_and_rollback(self):
        first, second = self.save(), self.save(4)
        self.put('meadow', first)
        with connection(self.db, write=True) as conn:
            conn.execute("""CREATE TRIGGER reject_release BEFORE UPDATE OF retained ON samples
                         WHEN NEW.retained=0 BEGIN SELECT RAISE(ABORT, 'test rollback'); END""")
        self.assertEqual(self.put('meadow', second).status_code, 503)
        with connection(self.db) as conn:
            self.assertEqual(dict(conn.execute('SELECT id,retained FROM samples')), {first: 1, second: 0})
        self.assertEqual(self.points()[1]['capture']['sample']['sample_id'], first)
        with connection(self.db, write=True) as conn:
            conn.execute('DROP TRIGGER reject_release')
        def check_locked():
            with closing(sqlite3.connect(self.db.path, timeout=0)) as contender:
                with self.assertRaisesRegex(sqlite3.OperationalError, 'locked'):
                    contender.execute('BEGIN IMMEDIATE')
            return self.now
        api = create_app(self.db, check_locked).test_client()
        response = api.put(BASE+'/points/meadow/capture', json={'sample_id': second})
        self.assertEqual(response.json['worst_known_score'], 4)
        with connection(self.db) as conn:
            self.assertEqual(dict(conn.execute('SELECT id,retained FROM samples')), {first: 0, second: 1})

    def test_recorded_feedback_replacement_reset_failure_and_recovery(self):
        ctrl = VisitorFeedbackController(self.hw, stale_after_s=1, recorded_summary=lambda: trail_summary(self.db))
        ctrl.update_condition('unavailable', valid_until=None, now=0)
        now = 0

        def check(title, detail):
            nonlocal now
            now += 1
            ctrl._refresh_recorded()
            ctrl.handle_button_sample(False, now=now)
            ctrl.handle_button_sample(False, now=now + 0.1)
            ctrl.handle_button_sample(True, now=now + 0.2)
            ctrl.handle_button_sample(True, now=now + 0.3)
            ctrl.tick(now=now + 0.31, poll_button=False)
            self.assertEqual([v.strip() for v in self.hw.lcd_lines], [title, detail])
        check('Trail: Unknown', 'No trail data')
        self.put('ridge', self.save(2))
        check('Trail: Unknown', 'Careful at 480m')
        self.put('ridge', self.save(4))
        self.now += timedelta(days=1)
        check('Trail: Poor', 'Danger at 480m')

        self.assertTrue(self.hw.buzzer_on)
        self.assertEqual(self.hw.led_bar_mask, 1)
        ctrl.tick(now=now + 0.8, poll_button=False)
        self.assertFalse(self.hw.buzzer_on)
        self.reset()
        ctrl._refresh_recorded()
        ctrl.tick(now=now + 0.9, poll_button=False)
        self.assertFalse(any(line.strip() for line in self.hw.lcd_lines))
        check('Trail: Unknown', 'No trail data')
        moved = self.db.path.with_suffix('.offline')
        self.db.path.rename(moved)
        check('Trail: Unknown', 'Database error')
        moved.rename(self.db.path)
        check('Trail: Unknown', 'No trail data')

    def test_concurrent_capture_of_one_sample_at_five_points(self):
        key = self.save()
        points = self.points()

        ready = threading.Barrier(len(points))

        def capture(point):
            api = create_app(self.db, lambda: self.now).test_client()
            ready.wait(timeout=5)
            return api.put(f"{BASE}/points/{point['point_id']}/capture", json={'sample_id': key})

        with ThreadPoolExecutor(max_workers=5) as pool:
            responses = list(pool.map(capture, points))
        self.assertCountEqual([r.status_code for r in responses], [200, 409, 409, 409, 409])
        for r in responses:
            if r.status_code == 409:
                self.assertEqual(r.json['error']['code'], 'sample_already_assigned')
            else:
                self.assertEqual((r.json['context'], r.json['recorded_count']), ('recorded_demo', 1))
        saved = [p for p in self.points() if p['capture']]
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['capture']['sample']['sample_id'], key)
        self.assertEqual(self.summary()['distribution']['unknown'], 4)

    def test_missing_database_errors(self):
        key = 'missing'
        missing = Database(self.db.path.with_suffix('.missing'), 'simulation')
        api = create_app(missing).test_client()
        for response in (api.get(BASE+'/points'), api.get(BASE+'/summary'), api.post(BASE+'/reset'),
                         api.put(BASE+'/points/entrance/capture', json={'sample_id': key})):
            self.assertEqual((response.status_code, response.json['error']['code']), (503, 'database_unavailable'))
        self.assertFalse(missing.path.exists())

    def test_slow_reader_does_not_block_acquisition_or_button(self):
        started, release, acknowledged = threading.Event(), threading.Event(), threading.Event()
        original_buzzer = self.hw.set_buzzer

        def observe_buzzer(on):
            original_buzzer(on)
            if on:
                acknowledged.set()

        self.hw.set_buzzer = observe_buzzer
        def slow_summary(db):
            started.set()
            release.wait(3)
            return trail_summary(db)
        def exercise(device, lock, stop, emit, **kwargs):
            self.assertTrue(started.wait(1))
            self.assertTrue(lock.acquire(timeout=0.5))
            lock.release()
            sample = cycles(self.db)[0]['sample']
            emit(sample)
            self.assertEqual(len(cycles(self.db, limit=5)), 2)
            self.assertEqual(device.lcd_lines[0].strip(), '')
            device.button_pressed = True
            self.assertTrue(acknowledged.wait(1))
            release.set()
        self.now = datetime.now(timezone.utc)
        self.save()
        with patch.object(collector.Database, 'from_env', return_value=self.db), \
                patch.object(acquisition, 'SimulatedHardware', return_value=self.hw), \
                patch.object(collector, 'trail_summary', side_effect=slow_summary), \
                patch.object(acquisition, 'collect', side_effect=exercise):
            self.assertEqual(collector.main(['--feedback', 'demo']), 0)
        self.assertTrue(self.hw.closed)
