"""Stateless experimental Local Trail Condition Index for acquisition v1."""
import hashlib
import json
import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .hardware import ADC_MAX_RAW
from .sample import (
    DEFAULT_INTERVAL_S, MAX_INTERVAL_S, MIN_INTERVAL_S, UNITS, WIRING,
    sensor_max_age, tilt_degrees,
)

SCHEMA_VERSION = 1
ALGORITHM_VERSION = 'ltci-v1.2'
MODES = ('hardware', 'simulation')
STATES = ('good', 'good', 'caution', 'poor', 'poor')
TILT_AGREEMENT_DEG = 2e-6
LIMITATIONS = (
    'EXPERIMENTAL_ADC_DOMAINS',
    'EXPERIMENTAL_INCLINATION_THRESHOLDS',
    'NO_SAFETY_OR_ACCESSIBILITY_GUARANTEE',
)


def _number(value, lower=-math.inf, upper=math.inf):
    return type(value) in (int, float) and lower <= value <= upper and -math.inf < value < math.inf


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _utc(value):
    if not isinstance(value, str) or 'T' not in value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.utcoffset() == timedelta(0) else None
    except ValueError:
        return None


def _object(value):
    return value if isinstance(value, dict) else {}


def _ordered(values, count, minimum, maximum):
    return (
        isinstance(values, (list, tuple)) and len(values) == count
        and all(_number(value, minimum, maximum) for value in values)
        and all(left < right for left, right in zip(values, values[1:]))
    )


@dataclass(frozen=True)
class AdcDomains:
    """Observed ADC bands in increasing raw order, bound to exact profile bytes."""

    profile_sha256: str
    soil_bands_raw: tuple
    water_bands_raw: tuple

    def __post_init__(self):
        digest = self.profile_sha256
        if (not isinstance(digest, str) or len(digest) != 64
                or any(digit not in '0123456789abcdef' for digit in digest)):
            raise ValueError('Expected lowercase SHA-256 for ADC domains')
        for name, count in (('soil_bands_raw', 3), ('water_bands_raw', 2)):
            bands = getattr(self, name)
            message = f'Invalid {name}: expected {count} disjoint ascending ADC bands'
            if not isinstance(bands, (list, tuple)) or len(bands) != count:
                raise ValueError(message)
            if any(
                not isinstance(band, (list, tuple)) or len(band) != 2
                or not all(_number(edge, 0, ADC_MAX_RAW) for edge in band) or band[0] > band[1]
                for band in bands
            ) or any(left[1] >= right[0] for left, right in zip(bands, bands[1:])):
                raise ValueError(message)
            object.__setattr__(self, name, tuple(map(tuple, bands)))


NP07_DOMAINS = AdcDomains(
    profile_sha256='ba08a016481fe9d01aaf4ee81a00397b999297239e89a65afecb149b8ebd38a7',
    soil_bands_raw=((895, 1004), (1988, 2092), (2589, 2646)),
    water_bands_raw=((276, 353), (2328, 3156)),
)


@dataclass(frozen=True)
class IndexConfig:
    """Trusted acquisition cadence and experimental interpretation policy."""

    inclination_thresholds_deg: tuple = (4, 7, 10)
    acquisition_interval_s: float = DEFAULT_INTERVAL_S
    adc_domains: AdcDomains | None = None

    def __post_init__(self):
        if not _ordered(self.inclination_thresholds_deg, 3, 0, 180):
            raise ValueError('Expected three increasing inclination thresholds in [0, 180]')
        if not _number(self.acquisition_interval_s, MIN_INTERVAL_S, MAX_INTERVAL_S):
            raise ValueError(f'Acquisition interval must be in [{MIN_INTERVAL_S}, {MAX_INTERVAL_S}] seconds')
        if self.adc_domains is not None and not isinstance(self.adc_domains, AdcDomains):
            raise ValueError('Expected AdcDomains or None')
        object.__setattr__(self, 'inclination_thresholds_deg', tuple(self.inclination_thresholds_deg))


DEFAULT_CONFIG = IndexConfig()


@dataclass(frozen=True)
class _CalibrationProfile:
    reason: str | None
    sha256: str | None = None
    created_at: str | None = None
    mode: str | None = None
    soil_boundaries: tuple = ()
    water_boundary: float | None = None
    capture_id: str | None = None
    reference_g: tuple = ()

    def identity(self):
        return dict(created_at=self.created_at, sha256=self.sha256,
                    mode=self.mode, level_capture_id=self.capture_id)


def _boundaries(entry, labels, increases):
    boundaries = entry['boundaries_raw']
    captures = entry['capture_ids']
    if (
        entry['labels'] != labels or entry['raw_increases_with_wetness'] is not increases
        or not _ordered(boundaries, len(labels) - 1, 0, ADC_MAX_RAW)
        or not isinstance(captures, list) or len(captures) != len(labels)
        or not all(map(_text, captures)) or len(set(captures)) != len(labels)
    ):
        raise ValueError('Invalid analog calibration')
    return tuple(boundaries)


def _level_vector(vector):
    return (
        isinstance(vector, (tuple, list)) and len(vector) == 3
        and all(_number(component, -1.2, 1.2) for component in vector)
        and 0.8 < math.hypot(*vector) < 1.2
    )


def load_calibration_profile(path):
    """Read a #7 profile once, retaining a diagnostic on failure and hashing its bytes."""
    if path is None:
        return _CalibrationProfile('CALIBRATION_PROFILE_MISSING')
    try:
        data = Path(path).read_bytes()
    except FileNotFoundError:
        return _CalibrationProfile('CALIBRATION_PROFILE_MISSING')
    except (OSError, TypeError, ValueError):
        return _CalibrationProfile('CALIBRATION_PROFILE_UNREADABLE')

    identity = {'sha256': hashlib.sha256(data).hexdigest()}
    try:
        profile = json.loads(data)
        created_at, mode = profile['created_at'], profile['mode']
        if _utc(created_at) is None or mode not in MODES or not isinstance(profile['wiring'], dict):
            raise ValueError('Invalid profile metadata')
        identity.update(created_at=created_at, mode=mode)
        # Canonical JSON comparison also distinguishes boolean and integer pin values.
        if json.dumps(profile['wiring'], sort_keys=True) != json.dumps(WIRING, sort_keys=True):
            return _CalibrationProfile('CALIBRATION_WIRING_MISMATCH', **identity)
        if profile['pending'] != []:
            raise ValueError('Incomplete calibration')
        sensors = profile['sensors']
        soil = _boundaries(sensors['moisture'], ['dry', 'damp', 'wet'], True)
        (water,) = _boundaries(sensors['water'], ['dry', 'wet'], False)
        level = sensors['accelerometer']
        if not _text(level['capture_id']) or not _level_vector(level['reference_g']):
            raise ValueError('Invalid accelerometer reference')
        return _CalibrationProfile(None, **identity, soil_boundaries=soil, water_boundary=water,
                                   capture_id=level['capture_id'], reference_g=tuple(level['reference_g']))
    except (KeyError, TypeError, ValueError, RecursionError):
        return _CalibrationProfile('CALIBRATION_PROFILE_INVALID', **identity)


def _sensor_freshness(record, sample_at, evaluated_at, expected_max_age):
    if record is None:
        return 'SENSOR_MISSING', None
    if not isinstance(record, dict):
        return 'SENSOR_MALFORMED', None
    quality = record.get('quality')
    if quality == 'missing':
        return 'SENSOR_MISSING', None
    if quality == 'invalid':
        return 'SENSOR_INVALID', None
    if quality == 'stale':
        return 'SENSOR_STALE', None
    if quality != 'fresh' or record.get('valid') is not True or record.get('error') is not None:
        return 'SENSOR_MALFORMED', None
    measured_at = _utc(record.get('measured_at'))
    if measured_at is None:
        return 'MEASUREMENT_TIMESTAMP_INVALID', None
    if measured_at > evaluated_at or measured_at > sample_at:
        return 'MEASUREMENT_TIMESTAMP_FUTURE', None
    max_age = record.get('max_age_s')
    if not _number(max_age, 2 * MIN_INTERVAL_S, 2 * MAX_INTERVAL_S):
        return 'SENSOR_MAX_AGE_INVALID', None
    if max_age != expected_max_age:
        return 'SENSOR_MAX_AGE_MISMATCH', None

    # Round down to the last wire-representable microsecond within the limit.
    age_limit = timedelta(seconds=expected_max_age)
    if age_limit.total_seconds() > expected_max_age:
        age_limit -= timedelta(microseconds=1)
    if evaluated_at - measured_at > age_limit:
        return 'SENSOR_STALE', None
    try:
        return None, measured_at + age_limit
    except OverflowError:
        return 'MEASUREMENT_EXPIRY_UNREPRESENTABLE', None


def _value(record, sensor, field, minimum=-math.inf, maximum=math.inf):
    if _object(record.get('units')).get(field) != UNITS[sensor][field]:
        return None, 'SENSOR_UNITS_INVALID'
    value = _object(record.get('values')).get(field)
    if not _number(value, minimum, maximum):
        return None, 'SENSOR_VALUE_INVALID'
    return value, None


def _analog_factor(record, sensor, bands, profile_issue, profile):
    raw, issue = _value(record, sensor, 'raw')
    if issue:
        return None, issue
    if sensor == 'moisture' and raw == 0:
        return None, 'OUTSIDE_CALIBRATED_DOMAIN'
    if profile_issue:
        return None, profile_issue
    if (sensor == 'water' and profile.sha256 == NP07_DOMAINS.profile_sha256
            and bands[-1][1] < raw <= ADC_MAX_RAW):
        return dict(severity=0, condition='NOT_DETECTED', raw=raw,
                    calibration_support='extrapolated'), None
    if not bands[0][0] <= raw <= bands[-1][1]:
        return None, 'OUTSIDE_CALIBRATED_DOMAIN'
    if sensor == 'moisture':
        severity = bisect_right(profile.soil_boundaries, raw)
        condition = ('DRY', 'DAMP', 'WET')[severity]
    else:
        severity = int(raw <= profile.water_boundary)
        condition = ('NOT_DETECTED', 'DETECTED')[severity]
    calibration_support = (
        'observed_band' if any(low <= raw <= high for low, high in bands) else 'interpolated'
    )
    return dict(severity=severity, condition=condition, raw=raw,
                calibration_support=calibration_support), None


def _inclination_factor(record, sample, profile_issue, profile, thresholds):
    # The v1 calibrated angle has implicit degree units and inherits accelerometer quality.
    axes = []
    for axis in ('x_g', 'y_g', 'z_g'):
        value, issue = _value(record, 'accelerometer', axis, -1.5, 1.5)
        if issue:
            return None, issue
        axes.append(value)
    if not 0.5 < math.hypot(*axes) < 1.5:
        return None, 'ACCELEROMETER_MAGNITUDE_INVALID'
    if profile_issue:
        return None, profile_issue
    reference = _object(sample.get('level_reference'))
    if reference.get('status') != 'applied':
        return None, 'LEVEL_REFERENCE_NOT_APPLIED'
    vector = reference.get('reference_g')
    if (reference.get('capture_id') != profile.capture_id or not _level_vector(vector)
            or tuple(vector) != profile.reference_g or reference.get('error') is not None):
        return None, 'LEVEL_REFERENCE_MISMATCH'
    angle = sample.get('calibrated_tilt_deg')
    if angle is None:
        return None, 'CALIBRATED_TILT_MISSING'
    if not _number(angle, 0, 180):
        return None, 'CALIBRATED_TILT_INVALID'
    try:
        recomputed = tilt_degrees(axes, profile.reference_g)
    except ValueError:
        return None, 'ACCELEROMETER_MAGNITUDE_INVALID'
    if not math.isclose(angle, recomputed, rel_tol=0, abs_tol=TILT_AGREEMENT_DEG):
        return None, 'CALIBRATED_TILT_CONTRADICTORY'
    severity = bisect_right(thresholds, recomputed)
    return dict(severity=severity, condition=('LOW', 'MODERATE', 'HIGH', 'VERY_HIGH')[severity],
                calibrated_tilt_deg=recomputed), None


def _profile_issue(profile, mode, sample_at):
    if profile.reason:
        return profile.reason
    if profile.mode != mode:
        return 'CALIBRATION_MODE_MISMATCH'
    if sample_at is not None and _utc(profile.created_at) > sample_at:
        return 'CALIBRATION_CREATED_AFTER_SAMPLE'
    return None


def _select_domains(profile, configured):
    is_np07 = profile.sha256 == NP07_DOMAINS.profile_sha256
    domains = configured if configured is not None else (NP07_DOMAINS if is_np07 else None)
    if domains is None:
        return None, 'ADC_DOMAINS_REQUIRED'
    if domains.profile_sha256 != profile.sha256:
        return None, 'ADC_DOMAINS_PROFILE_MISMATCH'
    if is_np07 and domains != NP07_DOMAINS:
        return None, 'ADC_DOMAINS_CONFLICT_WITH_NP07_EVIDENCE'
    for bands, thresholds in ((domains.soil_bands_raw, profile.soil_boundaries),
                              (domains.water_bands_raw, (profile.water_boundary,))):
        if any(not left[1] < threshold < right[0]
               for left, right, threshold in zip(bands, bands[1:], thresholds)):
            return None, 'ADC_DOMAINS_THRESHOLD_MISMATCH'
    return domains, None


def _score(moisture, water, slope):
    base = max(moisture, 2 * water, slope)
    rules = {
        'R1': (2, moisture >= 1 and slope >= 1, 'DAMP_OR_WET_WITH_MODERATE_OR_STEEPER_TILT'),
        'R2': (3, moisture == 2 and slope >= 1, 'WET_WITH_MODERATE_OR_STEEPER_TILT'),
        'R3': (3, water == 1 and slope >= 1, 'SURFACE_WATER_WITH_MODERATE_OR_STEEPER_TILT'),
        'R4': (3, moisture >= 1 and slope >= 2, 'DAMP_OR_WET_WITH_HIGH_OR_STEEPER_TILT'),
        'R5': (4, (moisture == 2 or water == 1) and slope >= 2, 'WET_OR_SURFACE_WATER_WITH_HIGH_OR_STEEPER_TILT'),
        'R6': (4, moisture >= 1 and slope == 3, 'DAMP_OR_WET_WITH_VERY_HIGH_TILT'),
    }
    triggered = [dict(rule=rule, severity=severity, reason_code=reason)
                 for rule, (severity, active, reason) in rules.items() if active]
    return max([base, *(rule['severity'] for rule in triggered)]), base, triggered


def classify(sample, profile, *, evaluated_at, config=DEFAULT_CONFIG):
    """Return a JSON-ready LTCI v1 result; evaluated_at is an explicit UTC ISO string."""
    if profile is None:
        profile = _CalibrationProfile('CALIBRATION_PROFILE_MISSING')
    elif not isinstance(profile, _CalibrationProfile):
        profile = _CalibrationProfile('CALIBRATION_PROFILE_INVALID')
    if not isinstance(config, IndexConfig):
        raise TypeError('config must be an IndexConfig')

    sample = _object(sample)
    evaluation_time = _utc(evaluated_at)
    sample_time = _utc(sample.get('timestamp'))
    node, mode = sample.get('node_id'), sample.get('mode')
    version = sample.get('schema_version')
    sample_issues = []
    if type(version) is not int or version != 1:
        sample_issues.append('UNSUPPORTED_SAMPLE_SCHEMA')
    if not _text(node):
        sample_issues.append('NODE_ID_INVALID')
    if mode not in MODES:
        sample_issues.append('SAMPLE_MODE_INVALID')
    if sample_time is None:
        sample_issues.append('SAMPLE_TIMESTAMP_INVALID')
    if evaluation_time is None:
        sample_issues.append('EVALUATION_TIMESTAMP_INVALID')
    if sample_time is not None and evaluation_time is not None and sample_time > evaluation_time:
        sample_issues.append('SAMPLE_TIMESTAMP_FUTURE')
    if not isinstance(sample.get('sensors'), dict):
        sample_issues.append('SAMPLE_SENSORS_INVALID')

    profile_issue = _profile_issue(profile, mode, sample_time)
    domains, domains_issue = None, None
    if not profile_issue:
        domains, domains_issue = _select_domains(profile, config.adc_domains)
    factors = dict.fromkeys(('soil_moisture', 'surface_water', 'inclination'))
    inputs = {}
    ambient = dict.fromkeys(('temperature_c', 'humidity_pct'))
    reasons = sample_issues.copy()
    reasons.extend(issue for issue in (profile_issue, domains_issue) if issue)
    sensors = _object(sample.get('sensors'))
    # A bad node ID does not prevent interpretation of independently valid factors.
    usable_envelope = all(issue == 'NODE_ID_INVALID' for issue in sample_issues)
    deadlines = []
    if usable_envelope:
        for sensor, factor, bands in (
            ('moisture', 'soil_moisture', domains.soil_bands_raw if domains else None),
            ('water', 'surface_water', domains.water_bands_raw if domains else None),
            ('accelerometer', 'inclination', None),
        ):
            record = sensors.get(sensor)
            issue, deadline = _sensor_freshness(
                record, sample_time, evaluation_time, sensor_max_age(sensor, config.acquisition_interval_s)
            )
            if not issue:
                if sensor == 'accelerometer':
                    factors[factor], issue = _inclination_factor(
                        record, sample, profile_issue, profile, config.inclination_thresholds_deg
                    )
                else:
                    factors[factor], issue = _analog_factor(
                        record, sensor, bands, profile_issue or domains_issue, profile
                    )
            if not issue:
                deadlines.append(deadline)
            inputs[factor] = issue
            reasons.append(issue or f"{factor.upper()}_{factors[factor]['condition']}")
            if not issue:
                support = factors[factor].get('calibration_support')
                if support in ('interpolated', 'extrapolated'):
                    reasons.append(f'{factor.upper()}_{support.upper()}')

        record = sensors.get('environment')
        environment_issue, _ = _sensor_freshness(
            record, sample_time, evaluation_time, sensor_max_age('environment', config.acquisition_interval_s)
        )
        for field, maximum in (('temperature_c', 50), ('humidity_pct', 100)):
            issue = environment_issue
            if not issue:
                ambient[field], issue = _value(record, 'environment', field, 0, maximum)
            inputs[field] = issue

    score, base, triggered = None, None, []
    valid_until = None
    if not sample_issues and all(factor is not None for factor in factors.values()):
        score, base, triggered = _score(*(factor['severity'] for factor in factors.values()))
        reasons.extend(rule['reason_code'] for rule in triggered)
        valid_until = min(deadlines).isoformat()
    policy = dict(
        inclination_thresholds_deg=list(config.inclination_thresholds_deg),
        soil_thresholds_raw=list(profile.soil_boundaries) if domains else None,
        acquisition_interval_s=config.acquisition_interval_s,
        adc_domains_source=None,
        water_extrapolation_max_raw=ADC_MAX_RAW if domains == NP07_DOMAINS else None,
        requested_adc_profile_sha256=config.adc_domains.profile_sha256 if config.adc_domains else None,
    )
    for name, bands in (('soil', domains.soil_bands_raw if domains else None),
                        ('water', domains.water_bands_raw if domains else None)):
        policy[f'{name}_bands_raw'] = [list(band) for band in bands] if bands else None
        policy[f'{name}_domain_raw'] = [bands[0][0], bands[-1][1]] if bands else None
    if domains:
        policy['adc_domains_source'] = 'configured' if config.adc_domains else 'np-07'
    return dict(
        schema_version=SCHEMA_VERSION, algorithm_version=ALGORITHM_VERSION,
        node_id=node if _text(node) else None, sample_timestamp=sample.get('timestamp') if sample_time else None,
        evaluated_at=evaluated_at if evaluation_time else None, valid_until=valid_until,
        mode=mode if mode in MODES else None,
        calibration_profile=profile.identity(), score=score, state=STATES[score] if score is not None else 'unavailable',
        factors=factors, base_severity=base, triggered_rules=triggered, reason_codes=list(dict.fromkeys(reasons)),
        data_quality=dict(mandatory_valid=score is not None, inputs=inputs, limitations=list(LIMITATIONS)),
        ambient=ambient, experimental=True, config=policy,
    )
