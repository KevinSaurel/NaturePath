"""Recent environmental window analytics (up to the latest 100 acquisition cycles)."""
import statistics
from datetime import datetime, timezone
from itertools import islice

from .sample import UNITS, finite

DEFAULT_WINDOW_SIZE = 100
MAX_WINDOW_SIZE = 100

METRIC_SPECS = (
    ('ambient_temperature', 'Ambient air temperature (DHT11)', 'environment', 'temperature_c', '°C'),
    ('ambient_humidity', 'Ambient relative humidity (DHT11)', 'environment', 'humidity_pct', '%RH'),
    ('soil_moisture_raw', 'Soil moisture (raw ADC)', 'moisture', 'raw', 'count'),
    ('soil_moisture_mv', 'Soil moisture (voltage)', 'moisture', 'millivolts', 'mV'),
    ('water_level_raw', 'Water level (raw ADC)', 'water', 'raw', 'count'),
    ('water_level_mv', 'Water level (voltage)', 'water', 'millivolts', 'mV'),
    ('calibrated_inclination', 'Calibrated inclination', 'accelerometer', 'calibrated_tilt_deg', 'deg'),
    ('station_tilt_deg', 'Station tilt angle', 'accelerometer', 'tilt_deg', 'deg'),
)


def _value(cycle, sensor, field, unit):
    sample = cycle['sample']
    reading = sample.get('sensors', {}).get(sensor)
    if not isinstance(reading, dict):
        return None
    values, units = reading.get('values'), reading.get('units')
    if not isinstance(values, dict) or not isinstance(units, dict):
        return None
    quality = reading.get('quality')
    partial_dht = (sensor == 'environment' and quality == 'invalid'
                   and any(values.get(key) is None for key in UNITS[sensor]))
    if not partial_dht and (reading.get('valid') is not True or quality != 'fresh' or reading.get('error')):
        return None
    try:
        acquired = datetime.fromisoformat(sample['timestamp'])
        observed = datetime.fromisoformat(reading['measured_at'])
        age = (acquired - observed).total_seconds()
    except (KeyError, ValueError, TypeError):
        return None
    maximum = reading.get('max_age_s')
    if not finite(maximum) or maximum <= 0 or not 0 <= age <= maximum:
        return None
    if field == 'calibrated_tilt_deg':
        if any(units.get(axis) != 'g' or not finite(values.get(axis)) for axis in ('x_g', 'y_g', 'z_g')):
            return None
        factor = cycle.get('classification', {}).get('factors', {}).get('inclination') or {}
        value = factor.get(field)
    else:
        if units.get(field) != unit:
            return None
        value = values.get(field)
    if not finite(value):
        return None
    if sensor == 'environment' and not 0 <= value <= (50 if field == 'temperature_c' else 100):
        return None
    return value


def _window_time_range(window):
    """Compute actual [start, end] timestamps and duration across the selected cycles."""
    parsed = []
    for cycle in window:
        sample = cycle.get('sample') if isinstance(cycle, dict) else None
        raw_ts = sample.get('timestamp') if isinstance(sample, dict) else None
        if not isinstance(raw_ts, str) or not raw_ts.strip():
            continue
        try:
            dt = datetime.fromisoformat(raw_ts)
            epoch = dt.timestamp() if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc).timestamp()
            parsed.append((epoch, raw_ts))
        except ValueError:
            continue

    if not parsed:
        return {'start': None, 'end': None, 'duration_seconds': None}

    parsed.sort(key=lambda item: item[0])
    start_epoch, start_iso = parsed[0]
    end_epoch, end_iso = parsed[-1]
    return {
        'start': start_iso,
        'end': end_iso,
        'duration_seconds': round(max(0.0, end_epoch - start_epoch), 3),
    }


def compute_window_analytics(cycle_list, *, mode, window_size=DEFAULT_WINDOW_SIZE, computed_at=None):
    """Compute mean/median statistics over at most `window_size` cycles for a single mode."""
    if mode not in ('hardware', 'simulation'):
        raise ValueError('mode must be hardware or simulation')
    if not isinstance(window_size, int) or isinstance(window_size, bool) or not 1 <= window_size <= MAX_WINDOW_SIZE:
        raise ValueError(f'window_size must be an integer between 1 and {MAX_WINDOW_SIZE}')

    window = list(islice(cycle_list, window_size))
    for cycle in window:
        sample = cycle.get('sample') if isinstance(cycle, dict) else None
        cycle_mode = sample.get('mode') if isinstance(sample, dict) else None
        if cycle_mode != mode:
            raise ValueError(f'Mixed acquisition modes in analytics window: expected {mode}, got {cycle_mode}')

    cycle_count = len(window)
    if cycle_count == 0:
        window_status = 'empty'
    elif cycle_count < window_size:
        window_status = 'partial'
    else:
        window_status = 'full'

    timestamp_iso = computed_at or datetime.now(timezone.utc).isoformat()
    metrics = {}
    items = []
    series = [dict(timestamp=cycle['sample']['timestamp']) for cycle in window]

    for metric_key, label, sensor_name, field_name, default_unit in METRIC_SPECS:
        observations = [_value(cycle, sensor_name, field_name, default_unit) for cycle in window]
        valid_values = [value for value in observations if value is not None]
        for point, value in zip(series, observations):
            point[metric_key] = value

        valid_count = len(valid_values)
        excluded_count = cycle_count - valid_count
        available = valid_count > 0

        entry = {
            'metric': metric_key,
            'label': label,
            'sensor': sensor_name,
            'field': field_name,
            'unit': default_unit,
            'valid_count': valid_count,
            'excluded_count': excluded_count,
            'total_cycles': cycle_count,
            'available': available,
            'status': 'ok' if available else 'no_valid_values',
            'mean': round(statistics.mean(valid_values), 2) if available else None,
            'median': round(statistics.median(valid_values), 2) if available else None,
            'min': round(min(valid_values), 2) if available else None,
            'max': round(max(valid_values), 2) if available else None,
        }
        metrics[metric_key] = entry
        items.append(entry)

    distribution = dict.fromkeys(('good', 'caution', 'poor', 'unavailable'), 0)
    detected = water_count = 0
    for cycle, point in zip(window, series):
        classification = cycle.get('classification', {})
        state = classification.get('state')
        score = classification.get('score')
        if state not in ('good', 'caution', 'poor') or type(score) is not int or not 0 <= score <= 4:
            state, score = 'unavailable', None
        point['ltci'] = score
        distribution[state] += 1
        factor = classification.get('factors', {}).get('surface_water') or {}
        condition = factor.get('condition')
        point['surface_water'] = None
        if condition in ('DETECTED', 'NOT_DETECTED') and point['water_level_raw'] is not None:
            point['surface_water'] = int(condition == 'DETECTED')
            water_count += 1
            detected += condition == 'DETECTED'

    config = window[0].get('classification', {}).get('config', {}) if window else {}
    return {
        'mode': mode,
        'window_size': window_size,
        'cycle_count': cycle_count,
        'window_status': window_status,
        'time_range': _window_time_range(window),
        'computed_at': timestamp_iso,
        'stale_handling': 'Cycles with missing, invalid, or stale sensor readings are excluded per metric.',
        'ltci': dict(distribution=distribution, valid_count=cycle_count - distribution['unavailable'],
                     excluded_count=distribution['unavailable']),
        'surface_water': dict(detected_count=detected, valid_count=water_count,
                              excluded_count=cycle_count - water_count, unit='%',
                              detected_percent=round(100 * detected / water_count, 2) if water_count else None),
        'metrics': metrics,
        'items': items,
        'series': series,
        'thresholds': {key: config.get(key) for key in ('soil_thresholds_raw', 'inclination_thresholds_deg')},
    }


def recent_analytics(db, *, limit=DEFAULT_WINDOW_SIZE, clock=None):
    """Query the latest `limit` cycles for `db.mode` and compute window statistics."""
    from .storage import cycles

    now_iso = (clock() if clock is not None else datetime.now(timezone.utc)).isoformat()
    window = cycles(db, limit=limit)
    return compute_window_analytics(window, mode=db.mode, window_size=limit, computed_at=now_iso)
