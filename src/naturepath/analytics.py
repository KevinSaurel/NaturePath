"""Recent environmental window analytics (up to the latest 100 acquisition cycles)."""
import math
import statistics
from datetime import datetime, timezone

DEFAULT_WINDOW_SIZE = 100
MAX_WINDOW_SIZE = 100

METRIC_SPECS = (
    ('ambient_temperature', 'Ambient air temperature (DHT11)', 'environment', 'temperature_c', '°C'),
    ('ambient_humidity', 'Ambient relative humidity (DHT11)', 'environment', 'humidity_pct', '%'),
    ('soil_moisture_raw', 'Soil moisture (raw ADC)', 'moisture', 'raw', 'raw'),
    ('soil_moisture_mv', 'Soil moisture (voltage)', 'moisture', 'millivolts', 'mV'),
    ('water_level_raw', 'Water level (raw ADC)', 'water', 'raw', 'raw'),
    ('water_level_mv', 'Water level (voltage)', 'water', 'millivolts', 'mV'),
    ('station_tilt_deg', 'Station tilt angle', 'accelerometer', 'tilt_deg', 'deg'),
)


def extract_valid_numeric(reading, field_name):
    """Return (float_value, unit) if the reading and field are valid, else (None, None)."""
    if not isinstance(reading, dict):
        return None, None
    if reading.get('valid') is not True:
        return None, None
    if reading.get('quality') in ('missing', 'invalid', 'stale'):
        return None, None

    values = reading.get('values')
    if not isinstance(values, dict) or field_name not in values:
        return None, None

    raw_value = values[field_name]
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        return None, None
    numeric = float(raw_value)
    if not math.isfinite(numeric):
        return None, None

    units = reading.get('units')
    unit = None
    if isinstance(units, dict):
        candidate = units.get(field_name)
        if isinstance(candidate, str) and candidate.strip():
            unit = candidate.strip()

    return numeric, unit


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

    window = list(cycle_list)[:window_size]
    for cycle in window:
        sample = cycle.get('sample') if isinstance(cycle, dict) else None
        cycle_mode = sample.get('mode') if isinstance(sample, dict) else None
        if cycle_mode is not None and cycle_mode != mode:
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

    for metric_key, label, sensor_name, field_name, default_unit in METRIC_SPECS:
        valid_values = []
        resolved_unit = default_unit

        for cycle in window:
            sample = cycle.get('sample') if isinstance(cycle, dict) else None
            sensors = sample.get('sensors') if isinstance(sample, dict) else None
            reading = sensors.get(sensor_name) if isinstance(sensors, dict) else None
            value, unit = extract_valid_numeric(reading, field_name)
            if value is not None:
                valid_values.append(value)
                if unit is not None:
                    resolved_unit = unit

        valid_count = len(valid_values)
        excluded_count = cycle_count - valid_count
        available = valid_count > 0

        entry = {
            'metric': metric_key,
            'label': label,
            'sensor': sensor_name,
            'field': field_name,
            'unit': resolved_unit,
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

    return {
        'mode': mode,
        'window_size': window_size,
        'cycle_count': cycle_count,
        'window_status': window_status,
        'time_range': _window_time_range(window),
        'computed_at': timestamp_iso,
        'stale_handling': 'Cycles with missing, invalid, or stale sensor readings are excluded per metric.',
        'metrics': metrics,
        'items': items,
    }


def recent_analytics(db, *, limit=DEFAULT_WINDOW_SIZE, clock=None):
    """Query the latest `limit` cycles for `db.mode` and compute window statistics."""
    from .storage import cycles

    now_iso = (clock() if clock is not None else datetime.now(timezone.utc)).isoformat()
    window = cycles(db, limit=limit)
    return compute_window_analytics(window, mode=db.mode, window_size=limit, computed_at=now_iso)