"""Read-only monitoring dashboard shell and asset checks."""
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
        self.assertIn('Latest 100 cycles', page)
        self.assertIn('data-panel="weather"', page)
        self.assertIn('Weather estimates by Open-Meteo', page)
        self.assertNotIn('calibration.js', page)
        response.close()

        script = self.client.get('/static/monitoring.js')
        self.assertEqual(script.status_code, 200)
        source = script.get_data(as_text=True)
        self.assertIn("getJson('/history?limit=100')", source)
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
