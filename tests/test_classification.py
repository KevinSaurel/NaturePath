"""LTCI v1 decision, contract and historical replay tests."""
import copy
import csv
import json
import math
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta
from itertools import combinations, product
from pathlib import Path
from unittest.mock import patch

from naturepath.classification import AdcDomains, IndexConfig, classify, load_calibration_profile
from naturepath.sample import WIRING, make_sample

ROOT = Path(__file__).resolve().parents[1]
REAL_PROFILE = ROOT / 'docs/evidence/np-07/profile.json'
PI_RUN = ROOT / 'docs/evidence/np-08/pi-run.jsonl'
NP09_EVIDENCE = ROOT / 'docs/evidence/np-09'
NOW = '2026-11-30T12:00:00+00:00'
MATRIX = (
    ((0, 1, 2, 3), (2, 3, 4, 4)),
    ((1, 2, 3, 4), (2, 3, 4, 4)),
    ((2, 3, 4, 4), (2, 3, 4, 4)),
)
SYNTHETIC_PROFILE = {
    'mode': 'simulation',
    'wiring': WIRING,
    'created_at': '2026-11-30T11:00:00+00:00',
    'pending': [],
    'sensors': {
        'moisture': dict(labels=['dry', 'damp', 'wet'], raw_increases_with_wetness=True,
                         boundaries_raw=[1496, 2340.5], capture_ids=['sim-dry', 'sim-damp', 'sim-wet']),
        'water': dict(labels=['dry', 'wet'], raw_increases_with_wetness=False,
                      boundaries_raw=[1340.5], capture_ids=['sim-no-water', 'sim-water']),
        'accelerometer': dict(capture_id='sim-level', reference_g=[0, 0, 1]),
    }
}


def simulation_sample(soil=1000, water=2000, angle=0, interval=5):
    epoch = datetime.fromisoformat(NOW).timestamp()
    radians = math.radians(angle)
    readings = {
        'moisture': dict(raw=soil, millivolts=800),
        'water': dict(raw=water, millivolts=1600),
        'accelerometer': dict(x_g=math.sin(radians), y_g=0, z_g=math.cos(radians), tilt_deg=angle),
        'environment': dict(temperature_c=22, humidity_pct=49),
        'button': dict(pressed=False),
    }
    for entry in readings.values():
        entry.update(ok=True, measured_at=epoch)
    sample = make_sample(readings, node_id='sim-node', mode='simulation', now=epoch, interval=interval,
                         reference=dict(status='applied', capture_id='sim-level', reference_g=[0, 0, 1], error=None))
    # Use the exact wire value for boundary fixtures, independent of acos rounding.
    sample['calibrated_tilt_deg'] = angle
    return sample


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'profile.json'
        self.profile = self.load(SYNTHETIC_PROFILE)
        self.domains = AdcDomains(self.profile.sha256, ((895, 1100), (1900, 2100), (2490, 2646)),
                                  ((276, 800), (1800, 3156)))
        self.config = IndexConfig(adc_domains=self.domains)

    def load(self, profile):
        self.path.write_text(json.dumps(profile))
        return load_calibration_profile(self.path)

    def classify(self, sample, config=None, *, evaluated_at=NOW):
        return classify(sample, self.profile, evaluated_at=evaluated_at,
                        config=self.config if config is None else config)

    def assert_unavailable(self, result, reason, factor=None):
        self.assertEqual(result['state'], 'unavailable')
        self.assertIsNone(result['score'])
        self.assertIsNone(result['base_severity'])
        self.assertIsNone(result['valid_until'])
        self.assertEqual(result['triggered_rules'], [])
        self.assertFalse(result['data_quality']['mandatory_valid'])
        self.assertIn(reason, result['reason_codes'])
        if factor is not None:
            self.assertEqual(result['data_quality']['inputs'][factor], reason)
            self.assertIsNone(result['factors'][factor])

    def test_decision_matrix_distribution_and_all_comparable_pairs(self):
        scores = {}
        states = Counter()
        for m, w, s in product(range(3), range(2), range(4)):
            with self.subTest(m=m, w=w, s=s):
                result = self.classify(simulation_sample((1000, 2000, 2500)[m], (2000, 700)[w], (0, 5, 8, 11)[s]))
                self.assertEqual(result['score'], MATRIX[m][w][s])
                self.assertEqual(min(4, s + max(m, 2 * w)), MATRIX[m][w][s])
                self.assertEqual(tuple(factor['severity'] for factor in result['factors'].values()), (m, w, s))
                self.assertEqual(result['state'], ('good', 'good', 'caution', 'poor', 'poor')[MATRIX[m][w][s]])
                scores[m, w, s] = result['score']
                states[result['state']] += 1
        self.assertEqual(states, {'good': 3, 'caution': 6, 'poor': 15})

        pairs = [(a, b) for a, b in combinations(sorted(scores), 2) if all(x <= y for x, y in zip(a, b))]
        self.assertEqual(len(pairs), 156)
        for better, worse in pairs:
            with self.subTest(better=better, worse=worse):
                self.assertLessEqual(scores[better], scores[worse])

    def test_threshold_boundaries_and_direction(self):
        for field, cases in (
            ('soil_moisture', ((1495.999, 'DRY'), (1496, 'DAMP'), (1496.001, 'DAMP'),
                               (2340.499, 'DAMP'), (2340.5, 'WET'), (2340.501, 'WET'))),
            ('surface_water', ((1340.499, 'DETECTED'), (1340.5, 'DETECTED'), (1340.501, 'NOT_DETECTED'))),
            ('inclination', ((0, 'LOW'), (3.999, 'LOW'), (4.001, 'MODERATE'),
                             (6.999, 'MODERATE'), (7.001, 'HIGH'),
                             (9.999, 'HIGH'), (10.001, 'VERY_HIGH'), (180, 'VERY_HIGH'))),
        ):
            keyword = {'soil_moisture': 'soil', 'surface_water': 'water', 'inclination': 'angle'}[field]
            for value, condition in cases:
                with self.subTest(field=field, value=value):
                    result = self.classify(simulation_sample(**{keyword: value}))
                    self.assertEqual(result['factors'][field]['condition'], condition)

    def test_inclination_boundaries_use_recomputed_angle_across_tolerance(self):
        for severity, threshold in enumerate((4, 7, 10), start=1):
            with self.subTest(threshold=threshold):
                with patch('naturepath.classification.tilt_degrees', return_value=threshold):
                    self.assertEqual(self.classify(simulation_sample(angle=threshold))['score'], severity)
                for direction, expected in ((-1, severity - 1), (1, severity)):
                    delta = direction * 0.0000005
                    sample = simulation_sample(angle=threshold + delta)
                    sample['calibrated_tilt_deg'] = threshold - delta
                    result = self.classify(sample)
                    self.assertEqual(result['score'], expected)
                    self.assertEqual(result['factors']['inclination']['severity'], expected)
                    computed = result['factors']['inclination']['calibrated_tilt_deg']
                    self.assertAlmostEqual(computed, threshold + delta, places=10)

    def test_configurable_thresholds_and_domains(self):
        profile = copy.deepcopy(SYNTHETIC_PROFILE)
        profile['sensors']['moisture']['boundaries_raw'] = [950, 990]
        profile['sensors']['water']['boundaries_raw'] = [2100]
        self.profile = self.load(profile)
        alternative = AdcDomains(self.profile.sha256, ((900, 940), (960, 980), (998, 1001)),
                                 ((1900, 2050), (2150, 2200)))
        config = IndexConfig(inclination_thresholds_deg=[2, 3, 8], adc_domains=alternative)
        result = self.classify(simulation_sample(angle=3.001), config)
        self.assertEqual(result['score'], 4)
        self.assertEqual(result['config']['inclination_thresholds_deg'], [2, 3, 8])
        self.assert_unavailable(self.classify(simulation_sample(soil=899), config),
                                'OUTSIDE_CALIBRATED_DOMAIN', 'soil_moisture')

    def test_malformed_configuration(self):
        for kwargs in (
            {'inclination_thresholds_deg': (4, 7)}, {'inclination_thresholds_deg': (4, 7, 7)},
            {'inclination_thresholds_deg': (4, 7, 181)}, {'adc_domains': {}},
            *({'acquisition_interval_s': value} for value in (True, '5', math.nan, math.inf, 0.000999, 86401)),
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                IndexConfig(**kwargs)
        with self.assertRaises(TypeError):
            self.classify(simulation_sample(), config={})

    def test_base_calibrated_tilt_and_independent_rules(self):
        for soil, water, angle, score, base, ids in (
            (1000, 2000, 11, 3, 3, []),
            (2500, 2000, 5, 3, 2, ['R1', 'R2']),
            (1000, 900, 5, 3, 2, ['R3']),
            (1000, 900, 8, 4, 2, ['R3', 'R5']),
            (2000, 2000, 8, 3, 2, ['R1', 'R4']),
            (2000, 2000, 11, 4, 3, ['R1', 'R4', 'R6']),
            (2500, 900, 11, 4, 3, ['R1', 'R2', 'R3', 'R4', 'R5', 'R6']),
        ):
            with self.subTest(soil=soil, water=water, angle=angle):
                sample = simulation_sample(soil, water, angle)
                sample['sensors']['accelerometer']['values']['tilt_deg'] = 0
                result = self.classify(sample)
                self.assertEqual((result['score'], result['base_severity']), (score, base))
                self.assertEqual([rule['rule'] for rule in result['triggered_rules']], ids)
                for rule in result['triggered_rules']:
                    self.assertIn(rule['reason_code'], result['reason_codes'])

    def test_missing_invalid_stale_and_malformed_mandatory_records(self):
        for sensor, factor in (('moisture', 'soil_moisture'), ('water', 'surface_water'),
                               ('accelerometer', 'inclination')):
            for replacement, reason in ((None, 'SENSOR_MISSING'), ([], 'SENSOR_MALFORMED'),
                                        ({'quality': 'missing'}, 'SENSOR_MISSING'),
                                        ({'quality': 'invalid'}, 'SENSOR_INVALID'),
                                        ({'quality': 'stale'}, 'SENSOR_STALE'),
                                        ({'quality': 'fresh', 'valid': 1}, 'SENSOR_MALFORMED')):
                with self.subTest(sensor=sensor, reason=reason):
                    sample = simulation_sample(2500, 700, 11)
                    sample['sensors'][sensor] = replacement
                    result = self.classify(sample)
                    self.assert_unavailable(result, reason, factor)
                    self.assertEqual(sum(entry is not None for entry in result['factors'].values()), 2)
            sample = simulation_sample()
            del sample['sensors'][sensor]
            self.assert_unavailable(self.classify(sample), 'SENSOR_MISSING', factor)

    def test_stale_original_measurements_including_cached_and_inclusive_max_age(self):
        sample = simulation_sample()
        reading = sample['sensors']['moisture']
        reading.update(measured_at='2026-11-30T11:59:55+00:00', cached=True, age_s=0)
        inclusive = '2026-11-30T12:00:05+00:00'
        self.assertEqual(self.classify(sample, evaluated_at=inclusive)['state'], 'good')
        stale = '2026-11-30T12:00:05.000001+00:00'
        self.assert_unavailable(self.classify(sample, evaluated_at=stale), 'SENSOR_STALE', 'soil_moisture')

    def test_forged_and_inconsistent_freshness_limits(self):
        sample = simulation_sample()
        water = sample['sensors']['water']
        water.update(measured_at='2026-11-29T12:00:00+00:00', max_age_s=100000)
        self.assert_unavailable(self.classify(sample), 'SENSOR_MAX_AGE_MISMATCH', 'surface_water')
        water['max_age_s'] = 10
        self.assert_unavailable(self.classify(sample), 'SENSOR_STALE', 'surface_water')
        water.update(measured_at=NOW, max_age_s=12)
        self.assert_unavailable(self.classify(sample), 'SENSOR_MAX_AGE_MISMATCH', 'surface_water')
        for sensor in ('moisture', 'water', 'accelerometer'):
            sample['sensors'][sensor]['max_age_s'] = 100000
        result = self.classify(sample)
        for factor in ('soil_moisture', 'surface_water', 'inclination'):
            self.assert_unavailable(result, 'SENSOR_MAX_AGE_MISMATCH', factor)
        water['max_age_s'] = 172801
        self.assert_unavailable(self.classify(sample), 'SENSOR_MAX_AGE_INVALID', 'surface_water')

    def test_non_default_cadence_and_supported_bounds(self):
        for interval, limit, deadline in (
            (0.001, 0.002, '2026-11-30T12:00:00.002000+00:00'),
            (1.2345678, 2.4691356, '2026-11-30T12:00:02.469135+00:00'),
            (86400, 172800, '2026-12-02T12:00:00+00:00'),
        ):
            with self.subTest(interval=interval):
                config = IndexConfig(acquisition_interval_s=interval, adc_domains=self.domains)
                sample = simulation_sample(interval=interval)
                self.assertEqual(sample['sensors']['water']['max_age_s'], limit)
                result = self.classify(sample, config, evaluated_at=deadline)
                self.assertEqual(result['state'], 'good')
                self.assertEqual(result['valid_until'], deadline)
                if interval < 3:
                    self.assertEqual(result['ambient']['temperature_c'], 22)
                expired = datetime.fromisoformat(deadline) + timedelta(microseconds=1)
                self.assert_unavailable(self.classify(sample, config, evaluated_at=expired.isoformat()),
                                        'SENSOR_STALE', 'surface_water')

    def test_cached_feedback_expires_on_earliest_observation_with_controlled_clock(self):
        sample = simulation_sample()
        sample['sensors']['water']['measured_at'] = '2026-11-30T11:59:51+00:00'
        cached = self.classify(sample)
        self.assertEqual(cached['state'], 'good')
        self.assertEqual(cached['valid_until'], '2026-11-30T12:00:01+00:00')
        published_at = datetime.fromisoformat(NOW)
        expiry = datetime.fromisoformat(cached['valid_until'])
        # Reference consumer of the result contract; no new samples or hardware.
        for elapsed, state in ((0, 'good'), (1, 'good'), (2, 'unavailable')):
            with self.subTest(elapsed=elapsed):
                clock_time = published_at + timedelta(seconds=elapsed)
                self.assertEqual(cached['state'] if clock_time <= expiry else 'unavailable', state)
                self.assertEqual(self.classify(sample, evaluated_at=clock_time.isoformat())['state'], state)

    def test_invalid_schema_envelope_and_observation_timestamps(self):
        for key, value, reason in (
            ('schema_version', True, 'UNSUPPORTED_SAMPLE_SCHEMA'),
            ('schema_version', 2, 'UNSUPPORTED_SAMPLE_SCHEMA'),
            ('node_id', ' ', 'NODE_ID_INVALID'), ('mode', 'other', 'SAMPLE_MODE_INVALID'),
            ('timestamp', '2026-11-30T12:00:01Z', 'SAMPLE_TIMESTAMP_FUTURE'),
            ('timestamp', '2026-11-30T12:00:00', 'SAMPLE_TIMESTAMP_INVALID'),
            ('sensors', [], 'SAMPLE_SENSORS_INVALID'),
        ):
            with self.subTest(key=key, value=value):
                sample = simulation_sample()
                sample[key] = value
                self.assert_unavailable(self.classify(sample), reason)
        self.assert_unavailable(self.classify(None), 'UNSUPPORTED_SAMPLE_SCHEMA')
        self.assert_unavailable(classify(simulation_sample(), self.profile, evaluated_at='today'),
                                'EVALUATION_TIMESTAMP_INVALID')

        for key, value, reason in (
            ('measured_at', None, 'MEASUREMENT_TIMESTAMP_INVALID'),
            ('measured_at', '2026-11-30T12:00:00+01:00', 'MEASUREMENT_TIMESTAMP_INVALID'),
            ('measured_at', '2026-11-30T12:00:01Z', 'MEASUREMENT_TIMESTAMP_FUTURE'),
            ('max_age_s', 0, 'SENSOR_MAX_AGE_INVALID'),
            ('max_age_s', True, 'SENSOR_MAX_AGE_INVALID'),
            ('max_age_s', float('nan'), 'SENSOR_MAX_AGE_INVALID'),
            ('max_age_s', math.inf, 'SENSOR_MAX_AGE_INVALID'),
        ):
            with self.subTest(key=key, value=value):
                sample = simulation_sample()
                sample['sensors']['water'][key] = value
                # 12:00:01 is earlier than evaluation but later than sample publication.
                result = self.classify(sample, evaluated_at='2026-11-30T12:00:02Z')
                self.assert_unavailable(result, reason, 'surface_water')
                self.assert_unavailable(self.classify(sample), reason, 'surface_water')

    def test_bad_units_values_and_inclination(self):
        for value in (None, float('nan'), math.inf, -math.inf, True, '1500', {}, [], 10**1000):
            with self.subTest(value=value):
                sample = simulation_sample()
                sample['sensors']['moisture']['values']['raw'] = value
                reason = 'OUTSIDE_CALIBRATED_DOMAIN' if value == 10**1000 else 'SENSOR_VALUE_INVALID'
                self.assert_unavailable(self.classify(sample), reason, 'soil_moisture')
        sample = simulation_sample()
        sample['sensors']['moisture']['units']['raw'] = '%'
        self.assert_unavailable(self.classify(sample), 'SENSOR_UNITS_INVALID', 'soil_moisture')
        for angle in (None, -0.01, 180.01, False, '4', float('nan'), math.inf):
            with self.subTest(angle=angle):
                sample = simulation_sample()
                sample['calibrated_tilt_deg'] = angle
                reason = 'CALIBRATED_TILT_MISSING' if angle is None else 'CALIBRATED_TILT_INVALID'
                self.assert_unavailable(self.classify(sample), reason, 'inclination')
        sample = simulation_sample()
        sample['sensors']['accelerometer']['values']['z_g'] = 0
        self.assert_unavailable(self.classify(sample), 'ACCELEROMETER_MAGNITUDE_INVALID', 'inclination')

    def test_contradictory_calibrated_tilt_cannot_produce_good(self):
        sample = simulation_sample(angle=30)
        sample['calibrated_tilt_deg'] = 0
        result = self.classify(sample)
        self.assert_unavailable(result, 'CALIBRATED_TILT_CONTRADICTORY', 'inclination')
        self.assertIn('SOIL_MOISTURE_DRY', result['reason_codes'])
        self.assertIn('SURFACE_WATER_NOT_DETECTED', result['reason_codes'])
        sample['calibrated_tilt_deg'] = 30 + 0.000001
        self.assertEqual(self.classify(sample)['score'], 3)
        sample['calibrated_tilt_deg'] = 30 + 0.000003
        self.assert_unavailable(self.classify(sample), 'CALIBRATED_TILT_CONTRADICTORY', 'inclination')

    def test_domain_extrema_and_probe_in_air(self):
        for soil, water, expected_score in ((895, 3156, 0), (2646, 276, 2)):
            self.assertEqual(self.classify(simulation_sample(soil, water))['score'], expected_score)
        for soil in (0, 894, 2647):
            result = self.classify(simulation_sample(soil=soil, water=500, angle=11))
            self.assert_unavailable(result, 'OUTSIDE_CALIBRATED_DOMAIN', 'soil_moisture')
            self.assertIn('SURFACE_WATER_DETECTED', result['reason_codes'])
            self.assertIn('INCLINATION_VERY_HIGH', result['reason_codes'])
        expanded = IndexConfig(adc_domains=AdcDomains(
            self.profile.sha256, ((0, 1100), (1900, 2100), (2490, 4095)), self.domains.water_bands_raw
        ))
        self.assert_unavailable(self.classify(simulation_sample(soil=0), expanded),
                                'OUTSIDE_CALIBRATED_DOMAIN', 'soil_moisture')
        for water in (275, 3157):
            self.assert_unavailable(self.classify(simulation_sample(water=water)),
                                    'OUTSIDE_CALIBRATED_DOMAIN', 'surface_water')

    def test_missing_malformed_and_incompatible_profiles(self):
        sample = simulation_sample()
        for profile in (None, load_calibration_profile(None), load_calibration_profile(self.path.with_name('missing'))):
            self.assert_unavailable(classify(sample, profile, evaluated_at=NOW), 'CALIBRATION_PROFILE_MISSING')

        for relative_path, bad_value, reason in (
            (('created_at',), 'bad time', 'CALIBRATION_PROFILE_INVALID'),
            (('created_at',), '2026-11-30T13:00:00Z', 'CALIBRATION_CREATED_AFTER_SAMPLE'),
            (('pending',), ['moisture'], 'CALIBRATION_PROFILE_INVALID'),
            (('wiring', 'water', 'channel'), 1, 'CALIBRATION_WIRING_MISMATCH'),
            (('wiring', 'moisture', 'channel'), False, 'CALIBRATION_WIRING_MISMATCH'),
            (('sensors', 'water', 'raw_increases_with_wetness'), True, 'CALIBRATION_PROFILE_INVALID'),
            (('sensors', 'water', 'labels'), ['wet', 'dry'], 'CALIBRATION_PROFILE_INVALID'),
            (('sensors', 'water', 'capture_ids'), ['sim-water', 'sim-water'], 'CALIBRATION_PROFILE_INVALID'),
            (('sensors', 'moisture', 'boundaries_raw'), [2000, 1500], 'CALIBRATION_PROFILE_INVALID'),
            (('sensors', 'moisture', 'boundaries_raw'), [float('nan'), 2000], 'CALIBRATION_PROFILE_INVALID'),
            (('sensors', 'accelerometer', 'reference_g'), [0, 0, 2], 'CALIBRATION_PROFILE_INVALID'),
            (('sensors', 'accelerometer', 'capture_id'), '', 'CALIBRATION_PROFILE_INVALID'),
        ):
            with self.subTest(path=relative_path, value=bad_value):
                profile = copy.deepcopy(SYNTHETIC_PROFILE)
                parent = profile
                for part in relative_path[:-1]:
                    parent = parent[part]
                parent[relative_path[-1]] = bad_value
                self.assert_unavailable(classify(sample, self.load(profile), evaluated_at=NOW), reason)

        self.path.write_bytes(b'{not-json')
        invalid = load_calibration_profile(self.path)
        self.assert_unavailable(classify(sample, invalid, evaluated_at=NOW), 'CALIBRATION_PROFILE_INVALID')
        unreadable = load_calibration_profile(self.path.parent)
        self.assert_unavailable(classify(sample, unreadable, evaluated_at=NOW), 'CALIBRATION_PROFILE_UNREADABLE')
        self.assert_unavailable(classify(sample, load_calibration_profile(REAL_PROFILE), evaluated_at=NOW),
                                'CALIBRATION_MODE_MISMATCH')

    def test_applied_level_reference_provenance(self):
        for field, value, reason in (
            ('status', 'missing', 'LEVEL_REFERENCE_NOT_APPLIED'),
            ('capture_id', 'other-level', 'LEVEL_REFERENCE_MISMATCH'),
            ('reference_g', [0, 0.1, 1], 'LEVEL_REFERENCE_MISMATCH'),
            ('reference_g', [False, 0, 1], 'LEVEL_REFERENCE_MISMATCH'),
            ('error', 'reference problem', 'LEVEL_REFERENCE_MISMATCH'),
        ):
            with self.subTest(field=field, value=value):
                sample = simulation_sample()
                sample['level_reference'][field] = value
                self.assert_unavailable(self.classify(sample), reason, 'inclination')

    def test_adc_domains_require_matching_profile_and_coherent_bands(self):
        sample = simulation_sample()
        self.assert_unavailable(self.classify(sample, IndexConfig()), 'ADC_DOMAINS_REQUIRED', 'soil_moisture')
        changed = copy.deepcopy(SYNTHETIC_PROFILE)
        changed['created_at'] = '2026-11-30T11:01:00Z'
        self.profile = self.load(changed)
        self.assert_unavailable(self.classify(sample), 'ADC_DOMAINS_PROFILE_MISMATCH', 'surface_water')
        for soil, water in (
            (((895, 1500), (1900, 2100), (2490, 2646)), self.domains.water_bands_raw),
            (self.domains.soil_bands_raw, ((276, 800), (1000, 3156))),
        ):
            domains = AdcDomains(self.profile.sha256, soil, water)
            self.assert_unavailable(self.classify(sample, IndexConfig(adc_domains=domains)),
                                    'ADC_DOMAINS_THRESHOLD_MISMATCH')
        for malformed in (
            ((800, 799), (1900, 2100), (2490, 2646)), ((800, 1900), (1900, 2100), (2490, 2646)),
            ((False, 1000), (1900, 2100), (2490, 2646)), ((800, math.nan), (1900, 2100), (2490, 2646)),
            ((800, 1000), (1900, 2100), (2490, 4096)),
        ):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                AdcDomains(self.profile.sha256, malformed, self.domains.water_bands_raw)

    def test_adc_interpolation_preserves_the_numerical_index(self):
        for soil, water, expected_score, soil_support, water_support in (
            (1100, 1800, 0, 'observed_band', 'observed_band'),
            (1101, 1799, 0, 'interpolated', 'interpolated'),
            (1496, 1340.5, 2, 'interpolated', 'interpolated'),
        ):
            with self.subTest(soil=soil, water=water):
                result = self.classify(simulation_sample(soil, water))
                self.assertEqual(result['score'], expected_score)
                for name, expected in (('soil_moisture', soil_support), ('surface_water', water_support)):
                    self.assertEqual(result['factors'][name]['calibration_support'], expected)
                    self.assertEqual(name.upper() + '_INTERPOLATED' in result['reason_codes'],
                                     expected == 'interpolated')

    def test_ambient_and_button_failures_are_independent(self):
        sample = simulation_sample(soil=2500, angle=8)
        original = self.classify(sample)
        sample['sensors']['environment']['values']['humidity_pct'] = 101
        sample['sensors'].pop('button')
        degraded = self.classify(sample)
        self.assertEqual(degraded['ambient'], {'temperature_c': 22, 'humidity_pct': None})
        self.assertEqual(degraded['data_quality']['inputs']['humidity_pct'], 'SENSOR_VALUE_INVALID')
        sample['sensors']['environment']['values']['temperature_c'] = 51
        self.assertEqual(self.classify(sample)['data_quality']['inputs']['temperature_c'], 'SENSOR_VALUE_INVALID')
        sample['sensors']['environment']['quality'] = 'invalid'
        failed = self.classify(sample)
        self.assertEqual(failed['ambient'], {'temperature_c': None, 'humidity_pct': None})
        for field in ('score', 'state', 'factors', 'triggered_rules', 'reason_codes'):
            self.assertEqual(original[field], degraded[field])
            self.assertEqual(original[field], failed[field])

    def test_deterministic_json_contract_and_provenance(self):
        sample = simulation_sample()
        unchanged = copy.deepcopy(sample)
        result = self.classify(sample)
        self.assertEqual(result, self.classify(sample))
        self.assertEqual(sample, unchanged)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(result['schema_version'], 1)
        self.assertEqual(result['algorithm_version'], 'ltci-v1.2')
        self.assertEqual(result['node_id'], 'sim-node')
        self.assertEqual(result['sample_timestamp'], NOW)
        self.assertEqual(result['evaluated_at'], NOW)
        self.assertEqual(result['mode'], 'simulation')
        self.assertEqual(result['config']['acquisition_interval_s'], 5)
        self.assertEqual(result['config']['adc_domains_source'], 'configured')
        self.assertEqual(result['config']['requested_adc_profile_sha256'], self.profile.sha256)
        self.assertIs(result['experimental'], True)
        self.assertEqual(result['calibration_profile']['created_at'], SYNTHETIC_PROFILE['created_at'])
        self.assertEqual(result['calibration_profile']['level_capture_id'], 'sim-level')
        self.assertRegex(result['calibration_profile']['sha256'], r'^[a-f0-9]{64}$')

    def test_historical_pi_samples_with_real_profile(self):
        profile = load_calibration_profile(REAL_PROFILE)
        results = []
        for line in PI_RUN.read_text().splitlines():
            sample = json.loads(line)
            result = classify(sample, profile, evaluated_at=sample['timestamp'])
            results.append(result)
            with self.subTest(timestamp=sample['timestamp']):
                self.assert_unavailable(result, 'OUTSIDE_CALIBRATED_DOMAIN', 'soil_moisture')
                self.assertEqual(sample['sensors']['moisture']['values']['raw'], 0)
                self.assertEqual(result['mode'], 'hardware')
                self.assertEqual(result['sample_timestamp'], result['evaluated_at'])
                self.assertEqual(result['factors']['surface_water']['condition'], 'NOT_DETECTED')
                self.assertEqual(result['factors']['surface_water']['calibration_support'], 'observed_band')
                self.assertEqual(result['factors']['inclination']['condition'], 'VERY_HIGH')
                self.assertEqual(result['config']['adc_domains_source'], 'np-07')
                self.assertEqual(result['calibration_profile']['sha256'],
                                 'ba08a016481fe9d01aaf4ee81a00397b999297239e89a65afecb149b8ebd38a7')
                self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(len(results), 36)
        self.assertEqual(sum(r['ambient']['temperature_c'] is None for r in results), 2)
        self.assertTrue(all(datetime.fromisoformat(r['sample_timestamp']) < datetime.fromisoformat(NOW)
                            for r in results))

    def test_np07_domains_cannot_be_substituted(self):
        profile = load_calibration_profile(REAL_PROFILE)
        with PI_RUN.open() as archive:
            sample = json.loads(next(archive))
        domains = AdcDomains(profile.sha256, self.domains.soil_bands_raw, self.domains.water_bands_raw)
        result = classify(sample, profile, evaluated_at=sample['timestamp'], config=IndexConfig(adc_domains=domains))
        self.assert_unavailable(result, 'ADC_DOMAINS_CONFLICT_WITH_NP07_EVIDENCE', 'surface_water')
        self.assertEqual(result['factors']['inclination']['condition'], 'VERY_HIGH')
        self.path.write_bytes(REAL_PROFILE.read_bytes() + b'\n')
        reserialized = load_calibration_profile(self.path)
        result = classify(sample, reserialized, evaluated_at=sample['timestamp'])
        self.assert_unavailable(result, 'ADC_DOMAINS_REQUIRED', 'surface_water')
        self.assertNotEqual(result['calibration_profile']['sha256'], profile.sha256)
        self.assertIsNone(result['config']['adc_domains_source'])

    def test_np07_water_extrapolation_respects_adc_bounds_and_quality(self):
        profile = load_calibration_profile(REAL_PROFILE)
        with (NP09_EVIDENCE / 'samples.jsonl').open() as archive:
            sample = json.loads(next(archive))
        water = sample['sensors']['water']
        for raw, condition, support, score in (
            (276, 'DETECTED', 'observed_band', 2),
            (1340.5, 'DETECTED', 'interpolated', 2),
            (1341, 'NOT_DETECTED', 'interpolated', 1),
            (3156, 'NOT_DETECTED', 'observed_band', 1),
            (3157, 'NOT_DETECTED', 'extrapolated', 1),
            (4095, 'NOT_DETECTED', 'extrapolated', 1),
        ):
            with self.subTest(raw=raw):
                water['values']['raw'] = raw
                result = classify(sample, profile, evaluated_at=sample['timestamp'])
                self.assertEqual(result['factors']['surface_water']['condition'], condition)
                self.assertEqual(result['factors']['surface_water']['calibration_support'], support)
                self.assertEqual(result['score'], score)
                self.assertEqual('SURFACE_WATER_EXTRAPOLATED' in result['reason_codes'],
                                 support == 'extrapolated')
        for raw in (275, 4096):
            water['values']['raw'] = raw
            self.assert_unavailable(classify(sample, profile, evaluated_at=sample['timestamp']),
                                    'OUTSIDE_CALIBRATED_DOMAIN', 'surface_water')
        water['values']['raw'] = 3239
        water.update(quality='stale', valid=False)
        self.assert_unavailable(classify(sample, profile, evaluated_at=sample['timestamp']),
                                'SENSOR_STALE', 'surface_water')
        water.update(quality='fresh', valid=True)
        sample['sensors']['moisture']['values']['raw'] = 2647
        self.assert_unavailable(classify(sample, profile, evaluated_at=sample['timestamp']),
                                'OUTSIDE_CALIBRATED_DOMAIN', 'soil_moisture')

    def test_np09_replay_with_water_extrapolation(self):
        profile = load_calibration_profile(REAL_PROFILE)
        samples = list(map(json.loads, (NP09_EVIDENCE / 'samples.jsonl').read_text().splitlines()))
        original = list(map(json.loads, (NP09_EVIDENCE / 'classifications.jsonl').read_text().splitlines()))
        extrapolated = list(map(json.loads, (NP09_EVIDENCE / 'classifications-ltci-v1.1.jsonl').read_text().splitlines()))
        derived = list(map(json.loads, (NP09_EVIDENCE / 'classifications-ltci-v1.2.jsonl').read_text().splitlines()))
        self.assertEqual(len(samples), 6)
        self.assertEqual(len(original), 6)
        self.assertEqual(len(extrapolated), 6)
        self.assertEqual(len(derived), 6)
        for sample, previous, version_11, saved in zip(samples, original, extrapolated, derived):
            result = classify(sample, profile, evaluated_at=previous['evaluated_at'])
            self.assertEqual(result['config'].pop('soil_thresholds_raw'), [1496, 2340.5])
            self.assertEqual(result, saved)
            self.assertEqual(result, {**version_11, 'algorithm_version': 'ltci-v1.2', 'state': 'good'})
            self.assertEqual(result['sample_timestamp'], result['evaluated_at'])
            self.assertEqual((result['score'], result['state']), (1, 'good'))
            self.assertEqual(result['config']['water_extrapolation_max_raw'], 4095)
            self.assertIn('SURFACE_WATER_EXTRAPOLATED', result['reason_codes'])

    def test_original_calibration_bands_and_inclination_variability(self):
        batch_values = {}
        angle_counts = {'level': Counter(), '10': Counter()}
        profile = json.loads(REAL_PROFILE.read_text())
        reference = profile['sensors']['accelerometer']['reference_g']
        evidence = REAL_PROFILE.with_name('readings.csv')
        with evidence.open(newline='') as archive:
            for row in csv.DictReader(archive):
                sensor, label = row['sensor'], row['label']
                if sensor in ('moisture', 'water'):
                    batch_values.setdefault((sensor, label), []).append(int(row['raw']))
                if sensor != 'accelerometer':
                    continue
                capture = 'level' if label == 'level' else row['known_angle']
                if capture in angle_counts:
                    x, y, z = (float(row[axis]) for axis in ('x_g', 'y_g', 'z_g'))
                    a, b, c = reference
                    # Independent angle formula using atan2 of cross norm and dot product.
                    cross = math.hypot(y*c - z*b, z*a - x*c, x*b - y*a)
                    angle = math.degrees(math.atan2(cross, x*a + y*b + z*c))
                    angle_counts[capture][sum(angle >= threshold for threshold in (4, 7, 10))] += 1
        self.assertEqual(angle_counts, {'level': {0: 28, 1: 2}, '10': {1: 9, 2: 18, 3: 3}})
        with PI_RUN.open() as archive:
            sample = json.loads(next(archive))
        config = classify(sample, load_calibration_profile(REAL_PROFILE), evaluated_at=sample['timestamp'])['config']
        for sensor, key, labels in (('moisture', 'soil_bands_raw', ('dry', 'damp', 'wet')),
                                    ('water', 'water_bands_raw', ('wet', 'dry'))):
            observed = [batch_values[sensor, label] for label in labels]
            self.assertEqual(config[key], [[min(batch), max(batch)] for batch in observed])
