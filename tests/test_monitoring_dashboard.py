"""NP-21 multipoint backoffice shell and local asset checks."""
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
        self.assertIn('Last 100 cycles', page)
        self.assertIn('rel="icon"', page)
        self.assertIn('trail-landscape.svg', page)
        self.assertNotIn('cdn.jsdelivr.net', page)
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
        self.assertIn("request('/measurements?include=snapshot')", source)
        self.assertIn("request('/analytics?limit=100')", source)
        self.assertIn("request('/trail/points')", source)
        script.close()

        stylesheet = self.client.get('/static/monitoring.css')
        self.assertEqual(stylesheet.status_code, 200)
        stylesheet.close()

        for asset in ('favicon.svg', 'monitoring-icons.svg', 'trail-landscape.svg'):
            with self.client.get('/static/' + asset) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, 'image/svg+xml')

    def test_trail_points_include_summary_of_the_same_snapshot(self):
        snapshot = self.client.get('/api/v1/trail/points').json
        self.assertEqual(snapshot['summary'], self.client.get('/api/v1/trail/summary').json)
        self.assertEqual(snapshot['summary']['total_count'], len(snapshot['points']))
        self.assertEqual(snapshot['summary']['distribution']['unknown'], len(snapshot['points']))


if __name__ == '__main__':
    unittest.main()
