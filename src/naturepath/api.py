"""Local station and recorded trail API. Run independently of the collector."""
import argparse
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

from .analytics import DEFAULT_WINDOW_SIZE, MAX_WINDOW_SIZE, recent_analytics
from .health import configured_monitor, safe_collect_health
from .weather import WeatherCache, effective_environment
from .storage import Database, cycles
from .trail import CaptureError, capture_point, reset_trail, trail_snapshot, trail_summary


MAX_HISTORY = 500


def history_filters(args):
    filters = {}
    for key in args:
        value = args[key]
        if len(args.getlist(key)) != 1 or not value.strip():
            raise ValueError(f'Expected one non-empty {key}')
        if key == 'limit':
            if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= MAX_HISTORY:
                raise ValueError(f'limit must be an integer from 1 to {MAX_HISTORY}')
            filters[key] = int(value)
        elif key in ('start', 'end'):
            try:
                instant = datetime.fromisoformat(value)
                if instant.utcoffset() is None:
                    raise ValueError
                filters[key] = instant.timestamp()
            except (ValueError, OverflowError):
                raise ValueError(f'{key} requires an ISO timestamp with a timezone') from None
        elif key in ('sensor', 'node', 'condition'):
            if key == 'condition' and value not in ('good', 'caution', 'poor', 'unavailable'):
                raise ValueError('Unknown classification condition')
            filters[key] = value
        else:
            raise ValueError(f'Unknown query parameter: {key}')
    if filters.get('start', float('-inf')) > filters.get('end', float('inf')):
        raise ValueError('start must precede or equal end')
    filters.setdefault('limit', 100)
    return filters


def analytics_filters(args):
    limit = DEFAULT_WINDOW_SIZE
    for key in args:
        value = args[key]
        if len(args.getlist(key)) != 1 or not value.strip():
            raise ValueError(f'Expected one non-empty {key}')
        if key == 'limit':
            if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= MAX_WINDOW_SIZE:
                raise ValueError(f'limit must be an integer from 1 to {MAX_WINDOW_SIZE}')
            limit = int(value)
        else:
            raise ValueError(f'Unknown query parameter: {key}')
    return limit


def create_app(database=None, clock=lambda: datetime.now(timezone.utc), weather=None, health_monitor=None):
    app = Flask(__name__)
    db = database or Database.from_env()

    weather = weather or WeatherCache(clock)
    monitor = health_monitor if health_monitor is not None else configured_monitor(db, clock=clock)

    def error(code, message, status):
        return jsonify(error=dict(code=code, message=message), mode=db.mode), status

    @app.after_request
    def prevent_cached_status(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/')
    def dashboard():
        """Render the operator dashboard, separate from calibration."""
        return render_template('monitoring.html')

    @app.get('/docs')
    def swagger_ui():
        return render_template('swagger.html')

    @app.get('/openapi.yaml')
    def openapi_spec():
        path = Path(__file__).resolve().parents[2] / 'openapi.yaml'
        return send_file(path, mimetype='application/yaml')

    @app.errorhandler(HTTPException)
    def http_error(exc):
        response = exc.get_response()
        response.data = app.json.dumps(dict(mode=db.mode, error=dict(
            code=exc.name.lower().replace(' ', '_'), message=exc.description)))
        response.content_type = 'application/json'
        return response

    @app.errorhandler(sqlite3.Error)
    def database_error(exc):
        app.logger.warning('Database access failed: %s', exc)
        return error('database_unavailable', 'Station database is inaccessible or incompatible', 503)

    def latest():
        records = cycles(db)
        return records[0] if records else None

    @app.before_request
    def validate_query():
        if request.endpoint in ('status', 'reading', 'points', 'summary',
                                'capture', 'reset', 'environment', 'system_health') and request.args:
            return error('invalid_query', 'This endpoint does not accept query parameters', 400)

    def classification_status(result, now):
        deadline = result['valid_until']
        if deadline is not None:
            stale = now > datetime.fromisoformat(deadline)
        else:
            acquired = datetime.fromisoformat(result['sample_timestamp'])
            age_seconds = (now - acquired).total_seconds()
            stale = age_seconds > 2 * result['config']['acquisition_interval_s']
        return dict(mode=db.mode, state='unavailable' if stale else result['state'],
                    score=None if stale else result['score'], stale=stale,
                    current=None if stale else result, last_known=result if stale else None)

    @app.get('/api/v1/status')
    def status():
        cycle = latest()
        if cycle is None:
            return error('no_samples', 'No persisted samples', 404)
        return jsonify(classification_status(cycle['classification'], clock()))

    def mark_reading_age(sample, now):
        for reading in sample['sensors'].values():
            measured = reading['measured_at']
            reading['stale_now'] = (reading['quality'] == 'stale' or
                                    (measured is not None and
                                     now > datetime.fromisoformat(measured).timestamp()
                                     + reading['max_age_s']))
        return sample

    @app.get('/api/v1/measurements')
    def measurements():
        if request.args and list(request.args.lists()) != [('include', ['snapshot'])]:
            return error('invalid_query', 'Expected include=snapshot', 400)
        cycle = latest()
        if cycle is None:
            return error('no_samples', 'No persisted samples', 404)
        now = clock()
        sample = mark_reading_age(cycle['sample'], now.timestamp())
        if request.args:
            sample['snapshot_at'] = now.isoformat()
            sample['classification_status'] = classification_status(cycle['classification'], now)
            sample['environment'] = effective_environment(sample, now.timestamp(), weather)
        return jsonify(sample)

    @app.get('/api/v1/measurements/<sensor>')
    def reading(sensor):
        cycle = latest()
        if cycle is None:
            return error('no_samples', 'No persisted samples', 404)
        sample = mark_reading_age(cycle['sample'], clock().timestamp())
        sensors = sample.pop('sensors')
        if sensor not in sensors:
            return error('sensor_not_found', 'Sensor absent from latest sample', 404)
        return jsonify(**sample, sensor=sensor, reading=sensors[sensor])

    @app.get('/api/v1/environment')
    def environment():
        cycle = latest()
        if cycle is None:
            return error('no_samples', 'No persisted samples', 404)
        return jsonify(effective_environment(cycle['sample'], clock().timestamp(), weather))

    @app.get('/api/v1/history')
    def history():
        try:
            filters = history_filters(request.args)
        except ValueError as exc:
            return error('invalid_query', str(exc), 400)
        return jsonify(mode=db.mode, cycles=cycles(db, **filters))

    @app.get('/api/v1/analytics')
    def analytics():
        try:
            limit = analytics_filters(request.args)
        except ValueError as exc:
            return error('invalid_query', str(exc), 400)
        return jsonify(recent_analytics(db, limit=limit, clock=clock))

    @app.get('/api/v1/system/health')
    def system_health():
        return jsonify(safe_collect_health(monitor, mode=db.mode))

    @app.get('/api/v1/trail/points')
    def points():
        return jsonify(mode=db.mode, **trail_snapshot(db))

    @app.get('/api/v1/trail/summary')
    def summary():
        return jsonify(mode=db.mode, **trail_summary(db))

    @app.put('/api/v1/trail/points/<point_id>/capture')
    def capture(point_id):
        body = request.get_json(silent=True)
        if (not isinstance(body, dict) or set(body) != {'sample_id'}
                or not isinstance(body['sample_id'], str) or not body['sample_id'].strip()):
            return error('invalid_request', 'Expected a JSON object with one non-empty sample_id string', 400)
        try:
            result = capture_point(db, point_id, body['sample_id'], clock)
        except CaptureError as exc:
            return error(exc.code, str(exc), exc.status)
        return jsonify(mode=db.mode, **result)

    @app.post('/api/v1/trail/reset')
    def reset():
        if request.get_data():
            return error('invalid_request', 'Reset expects an empty body', 400)
        return jsonify(mode=db.mode, **reset_trail(db))

    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=5000)
    args = parser.parse_args()
    create_app().run(host=args.host, port=args.port, debug=False, use_reloader=False)
