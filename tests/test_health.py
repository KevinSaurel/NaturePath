import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from naturepath.api import create_app
from naturepath.collector import cycle_writer
from naturepath.health import HealthMonitor, safe_collect_health
from naturepath.storage import Database, Retention, cycles, persist


class HealthTests(unittest.TestCase):
    def test_os_fixture_parsing_and_caching(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            thermal = root / 'temp'
            meminfo = root / 'meminfo'
            uptime = root / 'uptime'
            stat = root / 'stat'

            thermal.write_text('48250\n', encoding='utf-8')
            meminfo.write_text(
                'MemTotal:        4000000 kB\n'
                'MemFree:         1000000 kB\n'
                'MemAvailable:    2500000 kB\n',
                encoding='utf-8',
            )
            uptime.write_text('90061.5 12345.0\n', encoding='utf-8')
            stat.write_text('cpu  100 0 100 800 0 0 0 0 0 0\n', encoding='utf-8')

            db = Database(root / 'sim.db', 'simulation')
            now = datetime(2026, 12, 9, 12, 0, 0, tzinfo=timezone.utc)
            sample = {
                'mode': 'simulation',
                'node_id': 'pi-station-1',
                'timestamp': '2026-12-09T11:59:55+00:00',
                'sensors': {
                    'moisture': {
                        'valid': True,
                        'quality': 'fresh',
                        'measured_at': '2026-12-09T11:59:55+00:00',
                        'max_age_s': 10,
                        'values': {'raw': 1600},
                        'units': {'raw': 'raw'},
                    }
                },
            }
            classification = {
                'mode': 'simulation',
                'node_id': 'pi-station-1',
                'sample_timestamp': '2026-12-09T11:59:55+00:00',
                'state': 'good',
                'score': 92,
                'valid_until': None,
                'reason_codes': [],
                'config': {'acquisition_interval_s': 5},
            }
            persist(db, sample, classification, Retention())

            ticks = [100.0]
            monitor = HealthMonitor(
                db,
                interval_seconds=10.0,
                clock=lambda: now,
                monotonic=lambda: ticks[0],
                thermal_path=thermal,
                meminfo_path=meminfo,
                uptime_path=uptime,
                stat_path=stat,
                disk_path=root,
                mqtt_config={'enabled': False},
            )

            snap1 = monitor.snapshot()
            self.assertEqual(snap1['status'], 'ok')
            self.assertEqual(snap1['metrics']['cpu_temperature']['celsius'], 48.2)
            self.assertEqual(snap1['metrics']['cpu_temperature']['label'], 'Device CPU temperature')
            self.assertEqual(snap1['metrics']['memory']['used_percent'], 37.5)
            self.assertEqual(snap1['metrics']['uptime']['uptime_formatted'], '1d 1h 1m')
            self.assertEqual(snap1['services']['collector']['status'], 'running')
            self.assertEqual(snap1['services']['api']['status'], 'running')
            self.assertEqual(snap1['services']['mqtt']['status'], 'disabled')

            # Within interval -> cached
            ticks[0] = 104.0
            snap2 = monitor.snapshot()
            self.assertTrue(snap2['cached'])
            self.assertFalse(snap2['stale'])

            # Past interval -> refreshes CPU utilisation delta from /proc/stat
            stat.write_text('cpu  250 0 150 1600 0 0 0 0 0 0\n', encoding='utf-8')
            ticks[0] = 112.0
            snap3 = monitor.snapshot()
            self.assertFalse(snap3['cached'])
            self.assertEqual(snap3['metrics']['cpu_load']['cpu_percent'], 20.0)

    def test_endpoint_and_monitoring_failure_isolation(self):
        class BrokenMonitor:
            db = None
            interval_seconds = 10.0
            stale_after_seconds = 30.0

            def snapshot(self, *, force=False):
                raise RuntimeError('simulated thermal sensor crash')

            def record_collector_heartbeat(self, sample, **kwargs):
                raise RuntimeError('simulated heartbeat write failure')

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / 'sim.db', 'simulation')
            writer = cycle_writer(db, Retention(), health_monitor=BrokenMonitor())

            sample = {
                'mode': 'simulation',
                'node_id': 'pi-station-1',
                'timestamp': '2026-12-09T12:00:00+00:00',
                'sensors': {
                    'moisture': {
                        'valid': True,
                        'quality': 'fresh',
                        'measured_at': '2026-12-09T12:00:00+00:00',
                        'max_age_s': 10,
                        'values': {'raw': 1550},
                        'units': {'raw': 'raw'},
                    }
                },
            }
            classification = {
                'mode': 'simulation',
                'node_id': 'pi-station-1',
                'sample_timestamp': '2026-12-09T12:00:00+00:00',
                'state': 'good',
                'score': 95,
                'valid_until': None,
                'reason_codes': [],
                'config': {'acquisition_interval_s': 5},
            }

            # Acquisition persistence succeeds even when monitoring raises
            writer(sample, classification)
            persisted = cycles(db, limit=5)
            self.assertEqual(len(persisted), 1)

            # safe_collect_health and GET /api/v1/system/health degrade gracefully
            fallback = safe_collect_health(BrokenMonitor())
            self.assertEqual(fallback['status'], 'unavailable')

            app = create_app(database=db, health_monitor=BrokenMonitor())
            resp = app.test_client().get('/api/v1/system/health')
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.get_json()['status'], 'unavailable')


if __name__ == '__main__':
    unittest.main()