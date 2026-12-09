"""One local SQLite database per acquisition mode. WAL snapshots and serialized station writes."""
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4


@dataclass(frozen=True)
class Database:
    path: Path
    mode: str

    def __post_init__(self):
        if self.mode not in ('hardware', 'simulation'):
            raise ValueError('NATUREPATH_MODE must be hardware or simulation')

    @classmethod
    def from_env(cls):
        mode = os.getenv('NATUREPATH_MODE', 'hardware')
        filename = 'simulation.db' if mode == 'simulation' else 'naturepath.db'
        return cls(Path(os.getenv('NATUREPATH_DB_PATH', f'data/{filename}')), mode)


@dataclass(frozen=True)
class Retention:
    age_seconds: int = 86400
    max_samples: int = 10000

    def __post_init__(self):
        if not (0 < self.age_seconds < 2**63 and 0 < self.max_samples < 2**63):
            raise ValueError('Retention limits must be positive 64-bit integers')

    @classmethod
    def from_env(cls):
        return cls(int(os.getenv('NATUREPATH_MAX_AGE_SECONDS', 86400)),
                   int(os.getenv('NATUREPATH_MAX_SAMPLES', 10000)))


# A classification uses its sample's immutable key (one result per cycle).
SCHEMA = (
    "CREATE TABLE station (singleton INTEGER PRIMARY KEY CHECK(singleton=1), "
    "mode TEXT NOT NULL CHECK(mode IN ('simulation','hardware')))",
    """CREATE TABLE samples (
        id TEXT PRIMARY KEY NOT NULL, node_id TEXT NOT NULL, timestamp TEXT NOT NULL,
        observed REAL NOT NULL, metadata TEXT NOT NULL,
        retained INTEGER NOT NULL DEFAULT 0 CHECK(retained IN (0,1)))""",
    "CREATE INDEX sample_time ON samples(observed DESC,id DESC)",
    "CREATE INDEX ordinary_time ON samples(observed DESC,id DESC) WHERE retained=0",
    """CREATE TABLE readings (
        sample_id TEXT NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
        sensor TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY(sample_id,sensor))""",
    """CREATE TABLE classifications (
        sample_id TEXT PRIMARY KEY NOT NULL REFERENCES samples(id) ON DELETE CASCADE,
        state TEXT NOT NULL CHECK(state IN ('good','caution','poor','unavailable')),
        result TEXT NOT NULL)""",
)


@contextmanager
def connection(db, *, write=False, create=True):
    if write and create:
        db.path.parent.mkdir(parents=True, exist_ok=True)
    access = 'ro'
    if write:
        access = 'rwc' if create else 'rw'
    uri = db.path.absolute().as_uri() + '?mode=' + access
    with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        if write and conn.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
            raise sqlite3.OperationalError('WAL unavailable')
        conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        if write and create and version == 0:
            if conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                raise sqlite3.DatabaseError('Unrecognized database')
            for statement in SCHEMA:
                conn.execute(statement)
            conn.execute('INSERT INTO station VALUES (1,?)', (db.mode,))
            version = 1
        elif version not in (1, 2, 3):
            raise sqlite3.DatabaseError('Unsupported database schema')
        identity = conn.execute('SELECT mode FROM station WHERE singleton=1').fetchone()
        if not identity or identity[0] != db.mode:
            raise sqlite3.DatabaseError('Database acquisition mode mismatch')
        if write and version == 1:
            conn.execute("""CREATE TABLE trail_captures (
                point_id TEXT PRIMARY KEY NOT NULL,
                sample_id TEXT NOT NULL REFERENCES samples(id) ON DELETE RESTRICT,
                previously_retained INTEGER NOT NULL CHECK(previously_retained IN (0,1)))""")
            version = 2
        if write and version == 2:
            # No v2 record identifies the true location of a shared sample.
            duplicates = conn.execute("""SELECT sample_id, MAX(previously_retained)
                FROM trail_captures GROUP BY sample_id HAVING COUNT(*) > 1""").fetchall()
            for sample_id, prior_pin in duplicates:
                conn.execute('DELETE FROM trail_captures WHERE sample_id=?', (sample_id,))
                conn.execute('UPDATE samples SET retained=? WHERE id=?', (prior_pin, sample_id))
            conn.execute('ALTER TABLE trail_captures ADD COLUMN captured_at TEXT')
            conn.execute('CREATE UNIQUE INDEX trail_capture_sample ON trail_captures(sample_id)')
            conn.execute('PRAGMA user_version=3')
        yield conn


def encode(obj):
    return json.dumps(obj, allow_nan=False, separators=(',', ':'))


def persist(db, sample, classification, retention, *, now=None, sample_id=None):
    metadata = dict(sample)
    mode = metadata.pop('mode')
    node = metadata.pop('node_id')
    timestamp = metadata.pop('timestamp')
    readings = metadata.pop('sensors')
    result = dict(classification)
    if (mode != db.mode or result.pop('mode') != mode or result.pop('node_id') != node
            or result.pop('sample_timestamp') != timestamp):
        raise ValueError('Sample, classification and database provenance must agree')
    state = result.pop('state')
    if sample_id is None:
        sample_id = uuid4().hex
    with connection(db, write=True) as conn:
        conn.execute('INSERT INTO samples(id,node_id,timestamp,observed,metadata) VALUES(?,?,?,?,?)',
                     (sample_id, node, timestamp, datetime.fromisoformat(timestamp).timestamp(),
                      encode(metadata)))
        conn.executemany('INSERT INTO readings VALUES(?,?,?)',
                         ((sample_id, name, encode(record)) for name, record in readings.items()))
        conn.execute('INSERT INTO classifications VALUES(?,?,?)', (sample_id, state, encode(result)))
        cutoff = (time.time() if now is None else now) - retention.age_seconds
        conn.execute('DELETE FROM samples WHERE retained=0 AND observed < ?', (cutoff,))
        conn.execute("""DELETE FROM samples WHERE id IN (
            SELECT id FROM samples WHERE retained=0 ORDER BY observed DESC,id DESC LIMIT -1 OFFSET ?
        )""", (retention.max_samples,))
    return sample_id


def cycles(db, *, limit=1, start=None, end=None, node=None, condition=None, sensor=None):
    filters, params = [], []
    for predicate, value in (
        ('observed >= ?', start), ('observed <= ?', end), ('node_id = ?', node),
        ('state = ?', condition),
        ('EXISTS (SELECT 1 FROM readings WHERE sample_id=s.id AND sensor=?)', sensor),
    ):
        if value is not None:
            filters.append(predicate)
            params.append(value)
    where = ' WHERE ' + ' AND '.join(filters) if filters else ''
    with connection(db) as conn:
        rows = conn.execute("""
            SELECT s.*, c.state, c.result FROM samples s
            JOIN classifications c ON c.sample_id=s.id""" + where +
            ' ORDER BY observed DESC,id DESC LIMIT ?', (*params, limit)).fetchall()
        return cycle_records(conn, rows, db.mode)


def cycle_records(conn, rows, mode):
    """Expand selected sample/classification rows within their read snapshot."""
    if not rows:
        return []
    sensors_by_sample = {row['id']: {} for row in rows}
    placeholders = ','.join('?' for _ in sensors_by_sample)
    readings = conn.execute(
        f'SELECT sample_id,sensor,record FROM readings WHERE sample_id IN ({placeholders})',
        tuple(sensors_by_sample))
    for reading in readings:
        sensors_by_sample[reading['sample_id']][reading['sensor']] = json.loads(reading['record'])
    output = []
    for row in rows:
        key = row['id']
        common = dict(node_id=row['node_id'], mode=mode)
        sample = dict(json.loads(row['metadata']), **common, sample_id=key,
                      timestamp=row['timestamp'], sensors=sensors_by_sample[key])
        classification = dict(json.loads(row['result']), **common, sample_id=key,
                              classification_id=key, sample_timestamp=row['timestamp'],
                              state=row['state'])
        output.append(dict(sample=sample, classification=classification))
    return output
