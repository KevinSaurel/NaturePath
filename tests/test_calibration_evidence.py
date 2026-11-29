"""Offline regressions against the archived real evidence; no GPIO access."""
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from naturepath.calibration_evidence import analyse, export
from naturepath.calibration import FIELDS, summarise
from naturepath.hardware import tilt_degrees


ARCHIVE = Path(__file__).resolve().parents[1] / 'docs/evidence/np-07'


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.source = Path(self.temporary.name) / 'hardware'
        self.source.mkdir()
        self.records = json.loads((ARCHIVE / 'captures.json').read_text())['records']
        for record in self.records:
            self.write_record(record)
        (self.source / 'profile.json').write_bytes((ARCHIVE / 'profile.json').read_bytes())

    def write_record(self, record):
        path = self.source / f"capture-{record['id']}.json"
        path.write_text(json.dumps(record, indent=2) + '\n')

    def test_export_preserves_raw_values_and_sources_and_is_reproducible(self):
        before = {p.name: p.read_bytes() for p in self.source.iterdir()}
        output = Path(self.temporary.name) / 'export'
        result = export(self.source, output)
        self.assertEqual((result['capture_count'], result['sample_count']), (11, 320))
        self.assertEqual(json.loads((output / 'captures.json').read_text())['records'], self.records)
        self.assertEqual(json.loads((output / 'profile.json').read_text()),
                         json.loads((self.source / 'profile.json').read_text()))
        with (output / 'readings.csv').open(newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), 320)
        for row, (record, sample) in zip(rows, [(r, s) for r in self.records for s in r['samples']]):
            self.assertEqual(row['capture_id'], record['id'])
            for field, value in sample.items():
                self.assertEqual(float(row[field]), value)
        saved = {p.name: p.read_bytes() for p in output.iterdir()}
        export(self.source, output)
        self.assertEqual(saved, {p.name: p.read_bytes() for p in output.iterdir()})
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.source.iterdir()})
        angles = {b['known_angle']: b for b in result['batches'] if b['label'] == 'angle'}
        self.assertAlmostEqual(angles[30]['recomputed_mean_error_deg'], 4.78072254185244)
        self.assertTrue(all(b['max_abs_difference_from_default_zero_deg'] == 0
                            for b in result['batches'] if b['sensor'] == 'accelerometer'))

    def test_archive_hashes_match_reconstructed_sources(self):
        manifest = json.loads((ARCHIVE / 'analysis.json').read_text())['source_files']
        for entry in manifest:
            self.assertEqual(hashlib.sha256((self.source / entry['file']).read_bytes()).hexdigest(),
                             entry['sha256'])

    def test_rejects_simulation_corruption_and_reordered_samples(self):
        original = json.dumps(self.records[0])
        for mutation in ('mode', 'summary', 'timestamp', 'nan'):
            with self.subTest(mutation=mutation):
                record = json.loads(original)
                if mutation == 'mode':
                    record['mode'] = 'simulation'
                elif mutation == 'summary':
                    field = next(iter(record['summary']))
                    record['summary'][field]['mean'] += 1
                elif mutation == 'nan':
                    record['samples'][0]['timestamp'] = float('nan')
                else:
                    record['samples'].reverse()
                self.write_record(record)
                with self.assertRaises(ValueError):
                    analyse(self.source)
        self.write_record(json.loads(original))

    def test_rejects_profile_drift_and_source_output(self):
        profile = json.loads((self.source / 'profile.json').read_text())
        profile['sensors']['moisture']['boundaries_raw'][0] += 1
        (self.source / 'profile.json').write_text(json.dumps(profile))
        with self.assertRaisesRegex(ValueError, 'Saved profile'):
            analyse(self.source)
        for output in (self.source, self.source / 'export', self.source.parent):
            with self.assertRaisesRegex(ValueError, 'separate'):
                export(self.source, output)

    def test_limitations_follow_new_batches_and_changed_angle_values(self):
        environment = next(json.loads(json.dumps(r)) for r in self.records if r['sensor'] == 'environment')
        environment['id'] = 'additional-environment-batch'
        self.write_record(environment)
        angle = next(json.loads(json.dumps(r)) for r in self.records if r['known_angle'] == 30)
        profile = json.loads((self.source / 'profile.json').read_text())
        reference = profile['sensors']['accelerometer']['reference_g']
        for sample in angle['samples']:
            sample['tilt_deg'] = tilt_degrees([sample[k] for k in ('x_g', 'y_g', 'z_g')], reference)
        angle['summary'] = summarise(angle['samples'], FIELDS['accelerometer'])
        self.write_record(angle)
        _, _, report = analyse(self.source)
        self.assertEqual(report['capture_count'], 12)
        group = next(g for g in report['condition_batches'] if g['sensor'] == 'environment')
        self.assertEqual(group['batch_count'], 2)
        self.assertTrue(any('10 observed conditions have only one saved batch' in s for s in report['limitations']))
        self.assertEqual(len(report['default_zero_capture_ids']), 4)
        self.assertNotIn(angle['id'], report['default_zero_capture_ids'])

    def test_operator_context_is_explicit_and_bound_to_exact_sources(self):
        context = ARCHIVE / 'operator-clarifications.json'
        _, _, report = analyse(self.source, context)
        self.assertEqual(report['operator_context']['content'], json.loads(context.read_text()))
        output = Path(self.temporary.name) / 'with-context'
        export(self.source, output, context)
        before = {p.name: p.read_bytes() for p in output.iterdir()}
        export(self.source, output, context)
        self.assertEqual(before, {p.name: p.read_bytes() for p in output.iterdir()})
        self.assertEqual(json.loads((output / 'analysis.json').read_text()), report)
        environment = next(json.loads(json.dumps(r)) for r in self.records if r['sensor'] == 'environment')
        environment['id'] = 'new-session-batch'
        self.write_record(environment)
        with self.assertRaisesRegex(ValueError, 'exact source snapshot'):
            analyse(self.source, context)

    def test_analysis_without_context_does_not_inherit_session_assumptions(self):
        _, _, report = analyse(self.source)
        self.assertNotIn('operator_context', report)
        self.assertFalse(any('Poca agua' in s or 'instrument' in s or 'substrate' in s
                             for s in report['limitations']))


if __name__ == '__main__':
    unittest.main()
