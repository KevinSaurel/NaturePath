"""NaturePath v1 telemetry and experimental level-reference handling."""
import json
import math
from datetime import datetime, timezone

from .hardware import DHT_INTERVAL_S, WIRING, tilt_degrees

MIN_INTERVAL_S = 0.001
MAX_INTERVAL_S = 86400
DEFAULT_INTERVAL_S = 5

ADC_UNITS = {'raw': 'count', 'millivolts': 'mV'}
UNITS = {
    'moisture': ADC_UNITS, 'water': ADC_UNITS,
    'environment': {'temperature_c': '°C', 'humidity_pct': '%RH'},
    'accelerometer': {'x_g': 'g', 'y_g': 'g', 'z_g': 'g', 'tilt_deg': 'deg'},
    'button': {'pressed': 'boolean'},
}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


def level_reference(path, mode):
    """Only the level vector is consumed. Keep an explicit reason on failure."""
    result = dict(status='missing', capture_id=None, reference_g=None, error=None)
    if path is None:
        return result
    try:
        profile = json.loads(path.read_bytes())
        if profile['mode'] != mode or profile['wiring'] != WIRING:
            return {**result, 'status': 'incompatible', 'error': 'Mode or wiring mismatch'}
        entry = profile['sensors']['accelerometer']
        vector = entry['reference_g']
        if (not isinstance(vector, list) or len(vector) != 3 or not all(map(finite, vector))
                or not 0.8 < math.hypot(*vector) < 1.2):
            raise ValueError('Invalid level vector')
        capture_id = entry['capture_id']
        if not isinstance(capture_id, str) or not capture_id.strip():
            raise ValueError('Missing level capture ID')
        return dict(status='applied', capture_id=capture_id, reference_g=vector, error=None)
    except FileNotFoundError as exc:
        return {**result, 'error': str(exc)}
    except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        return {**result, 'status': 'invalid', 'error': str(exc)}


def sensor_max_age(name, interval):
    cadence = max(interval, DHT_INTERVAL_S) if name == 'environment' else interval
    return 2 * cadence


def sensor_sample(name, reading, now, interval):
    units = UNITS[name]
    result = dict(values=dict.fromkeys(units), units=units.copy(), measured_at=None,
                  age_s=None, max_age_s=sensor_max_age(name, interval), cached=False, valid=False,
                  quality='missing', error=None)
    if reading is None:
        result['error'] = 'Sensor reading missing'
        return result
    result['quality'] = 'invalid'
    try:
        partial = name == 'environment' and reading.get('partial') is True
        if reading['ok'] is not True and not partial:
            raise ValueError(reading.get('error') or 'Sensor read failed')
        timestamp = reading['measured_at']
        if not finite(timestamp) or timestamp > now:
            raise ValueError('Invalid or future observation time')
        result.update(measured_at=utc(timestamp), age_s=now - timestamp,
                      cached=reading.get('cached') is True)
        for field in units:
            value = reading.get(field) if name == 'environment' else reading[field]
            if field == 'pressed':
                if type(value) is not bool:
                    raise ValueError('Invalid button state')
            elif not finite(value):
                if name == 'environment':
                    result['error'] = reading.get('error') or f'Invalid measurement: {field}'
                    continue
                raise ValueError(f'Invalid measurement: {field}')
            result['values'][field] = value
        if result['error']:
            return result
        if result['age_s'] > result['max_age_s']:
            result.update(quality='stale', error='Observation exceeded maximum age')
        else:
            result.update(quality='fresh', valid=True)
    except (ValueError, TypeError, KeyError, OverflowError, OSError) as exc:
        result['error'] = str(exc)
    return result


def make_sample(readings, *, node_id, mode, now, interval, reference):
    sensors = {name: sensor_sample(name, readings.get(name), now, interval) for name in UNITS}
    accel = sensors['accelerometer']
    calibrated = None
    if reference['status'] == 'applied' and accel['quality'] in ('fresh', 'stale'):
        axes = [accel['values'][field] for field in ('x_g', 'y_g', 'z_g')]
        try:
            calibrated = tilt_degrees(axes, reference['reference_g'])
        except ValueError as exc:
            accel.update(valid=False, quality='invalid', error=str(exc))
    return dict(schema_version=1, node_id=node_id, timestamp=utc(now), mode=mode,
                sensors=sensors, level_reference=reference, calibrated_tilt_deg=calibrated)
