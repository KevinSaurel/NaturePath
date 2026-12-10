import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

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
                        'units': {'raw': 'count'},
                    }
                },
            }
            classification = {
                'mode': 'simulation',
                'node_id': 'pi-station-1',
                'sample_timestamp': '2026-12-09T11:59:55+00:00',
                'state': 'good',
                'score': 1,
                'valid_until': None,
                'reason_codes': [],
                'config': {'acquisition_interval_s': 5},
            }
            persist(db, sample, classification, Retention(), now=now.timestamp())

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
            self.assertEqual(snap1['status'], 'degraded')
            self.assertIsNone(snap1['metrics']['cpu_load']['cpu_percent'])
            self.assertIsNotNone(snap1['metrics']['cpu_load']['load_1m'])
            self.assertEqual(snap1['metrics']['cpu_temperature']['celsius'], 48.2)
            self.assertEqual(snap1['metrics']['cpu_temperature']['label'], 'Device CPU temperature')
            self.assertEqual(snap1['metrics']['memory']['used_percent'], 37.5)
            self.assertEqual(snap1['metrics']['uptime']['uptime_formatted'], '1d 1h 1m')
            self.assertEqual(snap1['services']['collector']['status'], 'unavailable')
            self.assertEqual(snap1['services']['collector']['acquisition_status'], 'operational')
            self.assertEqual(snap1['services']['sqlite']['status'], 'operational')
            self.assertEqual(snap1['services']['api']['status'], 'running')
            self.assertEqual(snap1['services']['mqtt']['status'], 'disabled')

            # Within interval -> cached
            ticks[0] = 104.0
            snap2 = monitor.snapshot()
            self.assertTrue(snap2['cached'])
            self.assertFalse(snap2['stale'])

            # Past interval -> refreshes CPU utilisation delta from /proc/stat
            stat.write_text('cpu  250 0 150 1500 100 0 0 0 80 20\n', encoding='utf-8')
            ticks[0] = 112.0
            with patch('naturepath.health._systemd_unit_state', return_value='active'):
                snap3 = monitor.snapshot()
            self.assertEqual(snap3['status'], 'ok')
            self.assertFalse(snap3['cached'])
            self.assertEqual(snap3['metrics']['cpu_load']['cpu_percent'], 20.0)

    def test_bad_monitor_settings_preserve_startup_and_cycles(self):
        for name in ('HEALTH_INTERVAL_SECONDS', 'HEALTH_STALE_SECONDS', 'COLLECTOR_STALE_SECONDS'):
            for value in ('0', '-1', 'nan', 'inf', 'oops', ''):
                with self.subTest(name=name, value=value), patch.dict(os.environ, {'NATUREPATH_' + name: value}):
                    with self.assertRaises(ValueError):
                        HealthMonitor.from_env()

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, NATUREPATH_HEALTH_INTERVAL_SECONDS='nan'):
            db = Database(Path(tmp) / 'sim.db', 'simulation')
            with self.assertLogs(level='WARNING'):
                writer = cycle_writer(db, Retention())
                client = create_app(db).test_client()
                health = client.get('/api/v1/system/health').json
            self.assertEqual((health['mode'], health['status']), ('simulation', 'unavailable'))
            ts = datetime.now(timezone.utc).isoformat()
            writer(dict(mode=db.mode, node_id='pi', timestamp=ts, sensors={}),
                   dict(mode=db.mode, node_id='pi', sample_timestamp=ts, state='unavailable'))
            self.assertEqual(len(client.get('/api/v1/history').json['cycles']), 1)

    def test_broker_reachability_and_publisher_unknown(self):
        for flag in (None, '0', '1', 'yes'):
            settings = {'NATUREPATH_MQTT_HOST': 'station', 'NATUREPATH_MQTT_PORT': '1884'}
            if flag is not None:
                settings['NATUREPATH_MQTT_ENABLED'] = flag
            with self.subTest(flag=flag), patch.dict(os.environ, settings, clear=True), patch(
                    'naturepath.health.socket.create_connection') as connect:
                monitor = HealthMonitor.from_env()
                mqtt = monitor._check_mqtt('now')
                if flag == '1':
                    connect.assert_called_once_with(('station', 1884), timeout=0.4)
                    self.assertEqual((mqtt['status'], mqtt['publisher_status']), ('reachable', 'unknown'))
                    connect.side_effect = OSError('refused')
                    self.assertEqual(monitor._check_mqtt('now')['status'], 'unavailable')
                else:
                    connect.assert_not_called()
                    self.assertEqual(mqtt['status'], 'unavailable' if flag == 'yes' else 'disabled')

    def test_database_identity_timestamps_and_independent_service_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = datetime.now(timezone.utc)
            ts = now.isoformat()
            db = Database(Path(tmp) / 'first.db', 'simulation')
            monitor = HealthMonitor(db, clock=lambda: now)
            other = HealthMonitor(Database(Path(tmp) / 'second.db', db.mode), clock=lambda: now)
            self.assertNotEqual(other.heartbeat_path, monitor.heartbeat_path)
            sample = dict(timestamp=ts, node_id='pi', mode=db.mode, sensors={})
            with patch('naturepath.collector.persist', side_effect=OSError('full')):
                cycle_writer(db, Retention(), health_monitor=monitor)(sample, {})
            original = json.loads(monitor.heartbeat_path.read_text())
            with patch('naturepath.health._systemd_unit_state', return_value='inactive'):
                services = monitor.snapshot()['services']
            self.assertEqual(services['collector']['status'], 'stopped')
            self.assertEqual(services['collector']['acquisition_status'], 'operational')
            self.assertFalse(services['sqlite']['readable'])
            self.assertEqual(services['sqlite']['status'], 'unavailable')
            other.heartbeat_path.write_text(json.dumps(original))
            self.assertEqual(other.snapshot()['services']['collector']['acquisition_status'], 'unavailable')
            for invalid in [dict(mode='hardware'), dict(timestamp='invalid'), dict(recorded_at='2030-01-01'),
                            dict(recorded_at='2099-01-01T00:00:00+00:00'), dict(node_id='')]:
                monitor.heartbeat_path.write_text(json.dumps(original | invalid))
                self.assertEqual(monitor.snapshot(force=True)['services']['collector']['acquisition_status'],
                                 'unavailable')
            past = '2020-01-01T00:00:00+00:00'
            monitor.heartbeat_path.write_text(json.dumps(original | dict(timestamp=past, recorded_at=past)))
            self.assertEqual(monitor.snapshot(force=True)['services']['collector']['acquisition_status'], 'stale')
            result = dict(state='good', sample_timestamp=ts, node_id='pi', mode=db.mode)
            cycle_writer(db, Retention(), health_monitor=monitor)(sample, result)
            self.assertEqual(monitor.snapshot(force=True)['services']['sqlite']['status'], 'operational')
            with patch('naturepath.collector.persist', side_effect=OSError('read only')):
                cycle_writer(db, Retention(), health_monitor=monitor)(sample, result)
            sqlite = monitor.snapshot(force=True)['services']['sqlite']
            self.assertTrue(sqlite['readable'])
            self.assertEqual(sqlite['status'], 'unavailable')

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
            published = []
            writer = cycle_writer(db, Retention(), publish=published.append, health_monitor=BrokenMonitor())
            timestamp = datetime.now(timezone.utc).isoformat()

            sample = {
                'mode': 'simulation',
                'node_id': 'pi-station-1',
                'timestamp': timestamp,
                'sensors': {
                    'moisture': {
                        'valid': True,
                        'quality': 'fresh',
                        'measured_at': timestamp,
                        'max_age_s': 10,
                        'values': {'raw': 1550},
                        'units': {'raw': 'count'},
                    }
                },
            }
            classification = {
                'mode': 'simulation',
                'node_id': 'pi-station-1',
                'sample_timestamp': timestamp,
                'state': 'good',
                'score': 1,
                'valid_until': None,
                'reason_codes': [],
                'config': {'acquisition_interval_s': 5},
            }

            # Acquisition persistence succeeds even when monitoring raises
            writer(sample, classification)
            persisted = cycles(db, limit=5)
            self.assertEqual(persisted, published)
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
