"""Exercise the released REST contract against a private, temporary simulation database."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import urlsplit
from uuid import UUID

import yaml
from jsonschema import Draft202012Validator
from openapi_spec_validator import validate

from naturepath.api import create_app
from naturepath.classification import IndexConfig, classify, load_calibration_profile
from naturepath.collector import SIMULATION_DOMAINS
from naturepath.hardware import SimulatedHardware
from naturepath.health import HealthMonitor
from naturepath.sample import level_reference, make_sample
from naturepath.storage import Database, Retention, connection, persist

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'docs/examples/simulation-profile.json'
BASE = '/api/v1/'


def route_path(rule):
    return re.sub(r'<(?:[^:<>]+:)?([^<>]+)>', r'{\1}', str(rule))


def check_routes(app, spec):
    actual = {(route_path(rule), method.lower()) for rule in app.url_map.iter_rules()
              if (rule.endpoint, str(rule)) not in {
                  ('dashboard', '/'),
                  ('static', '/static/<path:filename>'),
                  ('swagger_ui', '/docs'),
                  ('openapi_spec', '/openapi.yaml')
              }
              for method in rule.methods - {'HEAD', 'OPTIONS'}}
    declared = {(path, method) for path, operations in spec['paths'].items()
                for method in operations if method in ('get', 'put', 'post', 'patch', 'delete', 'trace', 'head', 'options')}
    assert actual == declared, f'Route differences: {actual ^ declared}'
    return declared


def save_cycle(db, now, serial, *, missing=False, partial=False, invalid_version=False):
    with patch('naturepath.hardware.random.uniform', return_value=0):
        raw = SimulatedHardware().read()
    for reading in raw.values():
        reading['measured_at'] = now.timestamp()
    if missing:
        del raw['water']
    if partial:
        raw['environment'].update(ok=False, partial=True, humidity_pct=None,
                                  error='Missing or out-of-range DHT11 field: humidity_pct')
    sample = make_sample(raw, node_id='demo', mode=db.mode, now=now.timestamp(),
                         interval=5, reference=level_reference(PROFILE, db.mode))
    result = classify(sample, load_calibration_profile(PROFILE), evaluated_at=now.isoformat(),
                      config=IndexConfig(adc_domains=SIMULATION_DOMAINS))
    if invalid_version:
        result['algorithm_version'] = 'unsupported-fixture'
    return persist(db, sample, result, Retention(), now=now.timestamp(), sample_id=UUID(int=serial).hex)


def exercise(directory, spec):
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db = Database(directory / 'station.db', 'simulation')
    weather = Mock()
    weather.lookup.return_value = ({'humidity_pct': 80}, now.isoformat(), 'available')
    # Fixed probe inputs keep the published health response reproducible across hosts.
    for name, value in {'thermal': 'nan', 'stat': 'cpu 10 0 5 85',
                        'meminfo': 'MemTotal: 1048576 kB\nMemAvailable: 524288 kB',
                        'uptime': '120.0 0'}.items():
        (directory / name).write_text(value)
    monitor = HealthMonitor(db, clock=lambda: now, thermal_path=directory / 'thermal',
                            stat_path=directory / 'stat', meminfo_path=directory / 'meminfo',
                            uptime_path=directory / 'uptime', disk_path='/',
                            mqtt_config={'enabled': False}, collector_unit='',
                            heartbeat_path=directory / 'heartbeat')
    app = create_app(db, lambda: now, weather, monitor)
    routes = check_routes(app, spec)
    client = app.test_client()
    router = app.url_map.bind('localhost')
    validator = Draft202012Validator(spec, format_checker=Draft202012Validator.FORMAT_CHECKER)
    seen = set()
    matched = set()
    count = 0

    def request(path, status=200, *, method='GET', code=None, **kwargs):
        nonlocal count
        url = BASE + path
        rule, _ = router.match(urlsplit(url).path, method=method, return_rule=True)
        route = route_path(rule), method.lower()
        operation = spec['paths'][route[0]][route[1]]
        if 'requestBody' in operation and status != 400:
            request_schema = operation['requestBody']['content']['application/json']['schema']
            validator.evolve(schema=request_schema).validate(kwargs['json'])
        response = client.open(url, method=method, **kwargs)
        assert response.status_code == status, (url, response.status_code, response.data)
        assert response.mimetype == 'application/json' and response.cache_control.no_store
        body = response.get_json()
        documented = operation['responses'][str(status)]
        if '$ref' in documented:
            documented = spec['components']['responses'][documented['$ref'].split('/')[-1]]
        schema = documented['content']['application/json']['schema']
        validator.evolve(schema=schema).validate(body)
        if code:
            assert body['error']['code'] == code, body
        if status == 200:
            seen.add(route)
        if body == documented['content']['application/json']['example']:
            matched.add((*route, str(status)))
        count += 1
        return body

    def capture(point, key, status=200, **kwargs):
        return request(f'trail/points/{point}/capture', status, method='PUT',
                       json={'sample_id': key}, **kwargs)

    for path, method in routes:
        relative = path.removeprefix(BASE).replace('{sensor}', 'water').replace('{point_id}', 'entrance')
        if '503' in spec['paths'][path][method]['responses']:
            body = {'json': {'sample_id': 'unknown'}} if method == 'put' else {}
            request(relative, 503, method=method.upper(), code='database_unavailable', **body)
        if method == 'get' and relative not in ('history', 'analytics'):
            request(relative + '?extra=x', 400, code='invalid_query')
    with connection(db, write=True):
        pass
    for path in ('status', 'measurements', 'environment', 'measurements/water'):
        request(path, 404, code='no_samples')
    request('history')
    assert request('analytics')['window_status'] == 'empty'
    request('trail/summary')
    disk = SimpleNamespace(total=16 * 1024**3, used=4 * 1024**3, free=12 * 1024**3)
    with (patch('naturepath.health.os.getloadavg', return_value=(0.2, 0.1, 0.1), create=True),
          patch('naturepath.health.os.cpu_count', return_value=4),
          patch('naturepath.health.os.getpid', return_value=1001),
          patch('naturepath.health.shutil.disk_usage', return_value=disk)):
        assert request('system/health')['metrics']['cpu_load']['cpu_percent'] is None
    with patch.object(monitor, 'snapshot', side_effect=ValueError('fixture')):
        assert request('system/health')['services']['sqlite']['readable'] is None
    key = save_cycle(db, now, 1)
    assert request('status')['current']['score'] is not None
    request('measurements')
    snapshot = request('measurements?include=snapshot')
    assert snapshot['sample_id'] == snapshot['classification_status']['current']['sample_id'] == snapshot['environment']['sample_id']
    request('history?limit=1')
    request('trail/points')
    for sensor in ('water', 'button', 'environment', 'moisture', 'accelerometer'):
        request('measurements/' + sensor)
    request('measurements/absent', 404, code='sensor_not_found')
    assert request('environment')['weather_status'] == 'not_needed'
    assert request('analytics')['window_status'] == 'partial'
    assert request('analytics?limit=1')['window_status'] == 'full'
    capture_op = spec['paths'][BASE + 'trail/points/{point_id}/capture']['put']
    payload = capture_op['requestBody']['content']['application/json']['example']
    assert payload == {'sample_id': key}
    request('trail/points/entrance/capture', method='PUT', json=payload)
    capture('meadow', key, 409, code='sample_already_assigned')
    capture('unknown', key, 404, code='point_not_found')
    capture('ridge', 'absent', 404, code='sample_not_found')
    now += timedelta(seconds=1)
    replacement = save_cycle(db, now, 2, partial=True)
    capture('entrance', replacement)
    assert request('trail/points')['points'][0]['capture']['sample']['sample_id'] == replacement
    request('trail/summary')
    environment = request('environment')['measurements']
    assert environment['temperature_c']['source'] == 'local' and environment['humidity_pct']['fallback']
    assert len(request('history?sensor=water&condition=good&node=demo&limit=2')['cycles']) == 2
    for point, serial in zip(('meadow', 'stream', 'ridge', 'lookout'), range(3, 7)):
        capture(point, save_cycle(db, now, serial))
    assert request('trail/summary')['score'] is not None
    now += timedelta(seconds=11)
    expired = request('status')
    assert expired['current'] is None and expired['last_known']['sample_id']
    assert request('measurements/water')['reading']['stale_now']
    capture('entrance', replacement, 409, code='sample_expired')
    unavailable = save_cycle(db, now, 7, missing=True)
    assert request('status')['current']['score'] is None
    assert request('measurements/water')['reading']['quality'] == 'missing'
    capture('entrance', unavailable, 409, code='sample_unavailable')
    capture('entrance', save_cycle(db, now, 8, invalid_version=True), 409, code='invalid_sample')
    for path in ('analytics?limit=101', 'history?limit=501', 'analytics?extra=x',
                 'history?extra=x', 'history?node=', 'history?limit=1&limit=1', 'status?q=x'):
        request(path, 400, code='invalid_query')
    capture('entrance', ' ', 400, code='invalid_request')
    request('trail/reset', 400, method='POST', json={}, code='invalid_request')
    assert request('trail/reset', method='POST')['recorded_count'] == 0
    for path, method, status, code in [('unknown', 'GET', 404, 'not_found'),
                                       ('status', 'POST', 405, 'method_not_allowed')]:
        response = client.open(BASE + path, method=method)
        assert response.status_code == status and response.json['error']['code'] == code
        validator.evolve(schema=spec['components']['schemas']['Error']).validate(response.json)
        count += 1
    assert routes == seen
    expected = {(path, method, status) for path, method in routes
                for status in spec['paths'][path][method]['responses']}
    assert matched == expected, f'Examples not reproduced: {expected - matched}'
    return count, len(matched)


if __name__ == '__main__':
    spec = yaml.safe_load((ROOT / 'openapi.yaml').read_text())
    validate(spec)
    with TemporaryDirectory() as tmp:
        count, matched = exercise(Path(tmp), spec)
    print(f"OpenAPI {spec['openapi']} valid. All {len(spec['paths'])} REST routes covered.")
    print(f'{count} Flask responses passed schema validation. Examples matched for all {matched} operation/status pairs.')
