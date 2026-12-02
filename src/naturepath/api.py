"""Read-only local station API. Run independently of the collector."""
import argparse
import sqlite3
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from .storage import Database, cycles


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


def create_app(database=None, clock=lambda: datetime.now(timezone.utc)):
    app = Flask(__name__)
    db = database or Database.from_env()

    def error(code, message, status):
        return jsonify(error=dict(code=code, message=message), mode=db.mode), status

    @app.after_request
    def prevent_cached_status(response):
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/')
    def dashboard():
        """Render the read-only operator dashboard, separate from calibration."""
        return render_template('monitoring.html')

    @app.errorhandler(HTTPException)
    def http_error(exc):
        response = exc.get_response()
        response.data = app.json.dumps(dict(mode=db.mode, error=dict(
            code=exc.name.lower().replace(' ', '_'), message=exc.description)))
        response.content_type = 'application/json'
        return response

    @app.errorhandler(sqlite3.Error)
    def database_error(exc):
        app.logger.warning('Database read failed: %s', exc)
        return error('database_unavailable', 'Station database is inaccessible or incompatible', 503)

    def latest():
        records = cycles(db)
        return records[0] if records else None

    @app.before_request
    def validate_query():
        if request.endpoint in ('status', 'measurements', 'reading') and request.args:
            return error('invalid_query', 'Only history accepts query parameters', 400)

    @app.get('/api/v1/status')
    def status():
        cycle = latest()
        if cycle is None:
            return error('no_samples', 'No persisted samples', 404)
        result = cycle['classification']
        deadline = result['valid_until']
        now = clock()
        if deadline is not None:
            stale = now > datetime.fromisoformat(deadline)
        else:
            acquired = datetime.fromisoformat(result['sample_timestamp'])
            age_seconds = (now - acquired).total_seconds()
            stale = age_seconds > 2 * result['config']['acquisition_interval_s']
        return jsonify(mode=db.mode, state='unavailable' if stale else result['state'],
                       score=None if stale else result['score'], stale=stale,
                       current=None if stale else result, last_known=result if stale else None)

    def latest_sample():
        cycle = latest()
        if cycle is None:
            return None
        sample = cycle['sample']
        now = clock().timestamp()
        for reading in sample['sensors'].values():
            measured = reading['measured_at']
            reading['stale_now'] = (reading['quality'] == 'stale' or
                                    (measured is not None and
                                     now > datetime.fromisoformat(measured).timestamp()
                                     + reading['max_age_s']))
        return sample

    @app.get('/api/v1/measurements')
    def measurements():
        sample = latest_sample()
        if sample is None:
            return error('no_samples', 'No persisted samples', 404)
        return jsonify(sample)

    @app.get('/api/v1/measurements/<sensor>')
    def reading(sensor):
        sample = latest_sample()
        if sample is None:
            return error('no_samples', 'No persisted samples', 404)
        sensors = sample.pop('sensors')
        if sensor not in sensors:
            return error('sensor_not_found', 'Sensor absent from latest sample', 404)
        return jsonify(**sample, sensor=sensor, reading=sensors[sensor])

    @app.get('/api/v1/history')
    def history():
        try:
            filters = history_filters(request.args)
        except ValueError as exc:
            return error('invalid_query', str(exc), 400)
        return jsonify(mode=db.mode, cycles=cycles(db, **filters))

    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=5000)
    args = parser.parse_args()
    create_app().run(host=args.host, port=args.port, debug=False, use_reloader=False)
