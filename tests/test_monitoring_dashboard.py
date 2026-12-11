"""Read-only monitoring dashboard and NP-21 multipoint backoffice shell checks."""
import tempfile
import unittest
from pathlib import Path

from naturepath.api import create_app
from naturepath.storage import Database, connection


class MonitoringDashboardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = Database(Path(directory.name) / 'station.db', 'simulation')
        with connection(database, write=True):
            pass
        self.client = create_app(database).test_client()

    def test_monitoring_dashboard_is_separate_from_calibration(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('NaturePath · Station monitoring', page)
        self.assertIn('monitoring.css', page)
        self.assertIn('monitoring.js', page)
        self.assertIn('Trail overview', page)
        self.assertIn('Station monitoring', page)
        self.assertIn('System health', page)
        self.assertIn('id="view-trail"', page)
        self.assertIn('id="view-monitoring"', page)
        self.assertIn('id="view-health"', page)
        self.assertIn('id="trail-offline-fallback"', page)
        self.assertIn('Latest 100 cycles', page)
        self.assertIn('data-panel="weather"', page)
        self.assertIn('Weather estimates by Open-Meteo', page)
        self.assertIn('do not guarantee trail safety or accessibility', page)
        self.assertNotIn('calibration.js', page)
        for metric in ('ltci', 'moisture', 'water', 'inclination', 'temperature', 'humidity'):
            self.assertIn(f'data-metric="{metric}"', page)
        response.close()

        script = self.client.get('/static/monitoring.js')
        self.assertEqual(script.status_code, 200)
        source = script.get_data(as_text=True)
        self.assertIn("getJson('/history?limit=100')", source)
        self.assertIn("getJson('/trail/points')", source)
        self.assertIn("getJson('/trail/summary')", source)
        self.assertIn('/trail/points/${encodeURIComponent(point.point_id)}/capture', source)
        self.assertIn("requestJson('/trail/reset', {method: 'POST'})", source)
        self.assertIn('Current data expired; showing the last known classification.', source)
        self.assertIn('Network error: the station API cannot be reached.', source)
        self.assertIn("getJson('/environment')", source)
        self.assertIn('Warning: estimated weather replaces missing local data.', source)
        script.close()

        stylesheet = self.client.get('/static/monitoring.css')
        self.assertEqual(stylesheet.status_code, 200)
        stylesheet.close()


if __name__ == '__main__':
    unittest.main()
