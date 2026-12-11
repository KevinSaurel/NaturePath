"""Recorded condition of five illustrative points on one route."""
import json
from datetime import datetime, timedelta, timezone

from .classification import ALGORITHM_VERSION, SCHEMA_VERSION, STATES
from .storage import connection, cycle_records

# Illustrative WGS84 positions and walking distances from the entrance.
POINTS = (
    ('entrance', 'Entrance', 43.2700, -2.9400, 0),
    ('meadow', 'Meadow', 43.2710, -2.9390, 150),
    ('stream', 'Stream crossing', 43.2720, -2.9380, 310),
    ('ridge', 'Ridge', 43.2730, -2.9370, 480),
    ('lookout', 'Lookout', 43.2740, -2.9360, 650),
)


class CaptureError(ValueError):
    def __init__(self, code, message, status):
        super().__init__(message)
        self.code = code
        self.status = status


def _capture_rows(conn, columns):
    version = conn.execute('PRAGMA user_version').fetchone()[0]
    if version == 1:
        return []
    timestamp = 't.captured_at' if version == 3 else 'NULL'
    # Serve the same unambiguous captures before and after the first v3 write.
    where = ''
    if version == 2:
        where = """WHERE t.sample_id IN (SELECT sample_id FROM trail_captures
                   GROUP BY sample_id HAVING COUNT(*)=1)"""
    return conn.execute(f"""
        SELECT t.point_id, {timestamp} AS captured_at, {columns} FROM trail_captures t
        JOIN samples s ON s.id=t.sample_id JOIN classifications c ON c.sample_id=s.id
        {where}
    """).fetchall()


def _points(captures):
    return [dict(point_id=key, label=label, latitude=lat, longitude=lon, distance_m=distance,
                 capture=captures.get(key))
            for key, label, lat, lon, distance in sorted(POINTS, key=lambda p: p[4])]


def _summary(conn):
    rows = _capture_rows(conn, "c.state, json_extract(c.result, '$.score') AS score")
    points = _points({row['point_id']: row for row in rows})
    distribution = dict(good=0, caution=0, poor=0, unknown=0)
    first = dict(first_poor=None, first_caution=None, first_unknown=None)
    scores = []
    for point in points:  # _points returns entrance-distance order
        capture = point['capture']
        state = capture['state'] if capture else 'unknown'
        distribution[state] += 1
        if capture:
            scores.append(capture['score'])
        key = 'first_' + state
        if key in first and first[key] is None:
            first[key] = dict(point_id=point['point_id'], distance_m=point['distance_m'])
    worst = max(scores, default=None)
    score = None if distribution['unknown'] else worst
    if score is None:
        state = 'poor' if distribution['poor'] else 'unavailable'
    else:
        state = STATES[score]
    return dict(context='recorded_demo', score=score, state=state, worst_known_score=worst, recorded_count=len(scores),
                total_count=len(points), distribution=distribution, **first)


def trail_snapshot(db):
    with connection(db) as conn:
        rows = _capture_rows(conn, 's.*, c.state, c.result')
        records = cycle_records(conn, rows, db.mode)
        points = _points({row['point_id']: dict(record, captured_at=row['captured_at'])
                          for row, record in zip(rows, records)})
        return dict(points=points, summary=dict(mode=db.mode, **_summary(conn)))


def trail_points(db):
    return trail_snapshot(db)['points']


def trail_summary(db):
    with connection(db) as conn:
        return _summary(conn)


def _validate(row, mode, now):
    if row is None:
        raise CaptureError('sample_not_found', 'Sample does not exist', 404)
    invalid = CaptureError('invalid_sample', 'Expected a valid LTCI v1.2 classification', 409)
    if row['state'] == 'unavailable':
        raise CaptureError('sample_unavailable', 'Classification is unavailable', 409)
    try:
        result = json.loads(row['result'])
        schema = result['schema_version']
        algorithm = result['algorithm_version']
        profile_mode = result['calibration_profile']['mode']
        score = result['score']
        valid = result['data_quality']['mandatory_valid']
        times = [datetime.fromisoformat(value) for value in
                 (row['timestamp'], result['evaluated_at'], result['valid_until'])]
    except (TypeError, KeyError, ValueError):
        raise invalid from None
    if (type(schema) is not int or schema != SCHEMA_VERSION or algorithm != ALGORITHM_VERSION
            or profile_mode != mode or valid is not True or type(score) is not int
            or not 0 <= score < len(STATES) or STATES[score] != row['state']
            or any(t.utcoffset() != timedelta(0) for t in times)):
        raise invalid
    acquired, evaluated, deadline = times
    if not acquired <= evaluated <= deadline or evaluated > now:
        raise invalid
    if now > deadline:
        raise CaptureError('sample_expired', 'Original classification deadline has passed', 409)


def _release(conn, old):
    if old and not old['previously_retained']:
        conn.execute("""UPDATE samples SET retained=0 WHERE id=?
                     AND NOT EXISTS (SELECT 1 FROM trail_captures WHERE sample_id=samples.id)""",
                     (old['sample_id'],))


def capture_point(db, point_id, sample_id, clock):
    if not any(point[0] == point_id for point in POINTS):
        raise CaptureError('point_not_found', 'Unknown trail point', 404)
    with connection(db, write=True, create=False) as conn:
        row = conn.execute("""SELECT s.timestamp, s.retained, c.state, c.result FROM samples s
                           LEFT JOIN classifications c ON c.sample_id=s.id WHERE s.id=?""",
                           (sample_id,)).fetchone()
        owner = conn.execute('SELECT point_id FROM trail_captures WHERE sample_id=?',
                             (sample_id,)).fetchone()
        if owner and owner['point_id'] != point_id:
            raise CaptureError('sample_already_assigned', 'Sample is already assigned to another point', 409)
        confirmed = clock().astimezone(timezone.utc)
        _validate(row, db.mode, confirmed)
        if owner:
            # A fresh retry can supply the first known confirmation time for v2.
            conn.execute("""UPDATE trail_captures SET captured_at=? WHERE point_id=?
                         AND captured_at IS NULL""", (confirmed.isoformat(), point_id))
            return _summary(conn)
        old = conn.execute('SELECT * FROM trail_captures WHERE point_id=?', (point_id,)).fetchone()
        conn.execute("""INSERT INTO trail_captures (point_id,sample_id,previously_retained,captured_at)
                     VALUES (?,?,?,?) ON CONFLICT(point_id) DO UPDATE SET sample_id=excluded.sample_id,
                     previously_retained=excluded.previously_retained, captured_at=excluded.captured_at""",
                     (point_id, sample_id, row['retained'], confirmed.isoformat()))
        conn.execute('UPDATE samples SET retained=1 WHERE id=?', (sample_id,))
        _release(conn, old)
        return _summary(conn)


def reset_trail(db):
    with connection(db, write=True, create=False) as conn:
        old = conn.execute('SELECT DISTINCT sample_id, previously_retained FROM trail_captures').fetchall()
        conn.execute('DELETE FROM trail_captures')
        for row in old:
            _release(conn, row)
        return _summary(conn)
