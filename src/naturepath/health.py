"""Raspberry Pi device health and station service telemetry with fault isolation."""
import json
import logging
import math
import os
import shutil
import socket
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .mqtt import broker_from_env, probe_broker
from .storage import cycles

DEFAULT_HEALTH_INTERVAL_S = 10.0
DEFAULT_STALE_MULTIPLIER = 3.0
DEFAULT_COLLECTOR_STALE_S = 30.0
THERMAL_ZONE_PATH = Path('/sys/class/thermal/thermal_zone0/temp')
MEMINFO_PATH = Path('/proc/meminfo')
UPTIME_PATH = Path('/proc/uptime')
PROC_STAT_PATH = Path('/proc/stat')


def format_duration(seconds):
    """Format seconds into a compact human-readable uptime string."""
    if seconds is None or seconds < 0:
        return 'Unavailable'
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f'{days}d')
    if hours or days:
        parts.append(f'{hours}h')
    if minutes or hours or days:
        parts.append(f'{minutes}m')
    else:
        parts.append(f'{secs}s')
    return ' '.join(parts)


def read_cpu_temperature(thermal_path=THERMAL_ZONE_PATH):
    """Read SoC CPU temperature in Celsius (distinct from ambient DHT11 temperature)."""
    raw_text = Path(thermal_path).read_text(encoding='utf-8').strip()
    raw_value = float(raw_text)
    if not math.isfinite(raw_value):
        raise ValueError('Invalid thermal reading')
    celsius = raw_value / 1000.0
    return {
        'available': True,
        'status': 'ok',
        'label': 'Device CPU temperature',
        'source': 'raspberry_pi_soc',
        'celsius': round(celsius, 1),
        'unit': '°C',
    }


def read_proc_stat_totals(stat_path=PROC_STAT_PATH):
    """Return (idle_ticks, total_ticks) from the aggregate `cpu` line in /proc/stat."""
    with Path(stat_path).open('r', encoding='utf-8') as handle:
        first_line = handle.readline().strip()
    parts = first_line.split()
    if not parts or parts[0] != 'cpu' or len(parts) < 5:
        raise ValueError('Unexpected /proc/stat format')
    ticks = [int(value) for value in parts[1:9]]
    idle = ticks[3] + (ticks[4] if len(ticks) > 4 else 0)
    return idle, sum(ticks)


def read_cpu_load(prev_totals=None, stat_path=PROC_STAT_PATH):
    """Read 1m/5m/15m load averages and CPU utilisation percentage."""
    try:
        loads = [round(value, 2) for value in os.getloadavg()]
    except (AttributeError, OSError) as exc:
        logging.warning('CPU load averages unavailable: %s', exc)
        loads = [None, None, None]
    cpu_count = os.cpu_count() or 1
    cpu_percent = None
    next_totals = None

    try:
        current_totals = read_proc_stat_totals(stat_path)
        next_totals = current_totals
        if prev_totals is not None:
            idle_delta = current_totals[0] - prev_totals[0]
            total_delta = current_totals[1] - prev_totals[1]
            if total_delta > 0 and 0 <= idle_delta <= total_delta:
                cpu_percent = round(100 * (total_delta - idle_delta) / total_delta, 1)
    except (ValueError, OSError) as exc:
        logging.warning('CPU utilisation unavailable: %s', exc)

    return {
        'available': cpu_percent is not None,
        'status': 'ok' if cpu_percent is not None else 'unavailable',
        'cpu_percent': cpu_percent,
        'unit': '%',
        'load_1m': loads[0],
        'load_5m': loads[1],
        'load_15m': loads[2],
        'cpu_count': cpu_count,
    }, next_totals


def read_memory(meminfo_path=MEMINFO_PATH):
    """Parse /proc/meminfo and return RAM usage in MiB and percent."""
    entries_kb = {}
    with Path(meminfo_path).open('r', encoding='utf-8') as handle:
        for line in handle:
            if ':' not in line:
                continue
            key, rest = line.split(':', 1)
            tokens = rest.strip().split()
            if tokens and tokens[0].isdigit():
                entries_kb[key.strip()] = int(tokens[0])

    if 'MemTotal' not in entries_kb or entries_kb['MemTotal'] <= 0:
        raise ValueError('MemTotal missing from meminfo')

    total_kb = entries_kb['MemTotal']
    if 'MemAvailable' in entries_kb:
        available_kb = entries_kb['MemAvailable']
    else:
        available_kb = (
            entries_kb.get('MemFree', 0)
            + entries_kb.get('Buffers', 0)
            + entries_kb.get('Cached', 0)
        )
    available_kb = max(0, min(total_kb, available_kb))
    used_kb = total_kb - available_kb

    return {
        'available': True,
        'status': 'ok',
        'total_mb': round(total_kb / 1024.0, 1),
        'used_mb': round(used_kb / 1024.0, 1),
        'available_mb': round(available_kb / 1024.0, 1),
        'used_percent': round((used_kb / total_kb) * 100.0, 1),
        'unit': 'MiB',
    }


def read_disk(disk_path=Path('/')):
    """Read filesystem usage for the given path."""
    target = Path(disk_path)
    usage = shutil.disk_usage(target)
    if usage.total <= 0:
        raise ValueError('Filesystem reported zero capacity')
    gib = 1024.0 ** 3
    return {
        'available': True,
        'status': 'ok',
        'path': str(target),
        'total_gb': round(usage.total / gib, 2),
        'used_gb': round(usage.used / gib, 2),
        'free_gb': round(usage.free / gib, 2),
        'used_percent': round((usage.used / usage.total) * 100.0, 1),
        'unit': 'GiB',
    }


def read_uptime(uptime_path=UPTIME_PATH):
    """Read system uptime in seconds from /proc/uptime."""
    raw = Path(uptime_path).read_text(encoding='utf-8').strip().split()
    if not raw:
        raise ValueError('Empty uptime file')
    seconds = float(raw[0])
    if seconds < 0:
        raise ValueError('Negative uptime value')
    return {
        'available': True,
        'status': 'ok',
        'uptime_seconds': round(seconds, 1),
        'uptime_formatted': format_duration(seconds),
    }


def _systemd_unit_state(unit_name):
    """Check systemd unit state if systemctl is present; return None if unavailable."""
    if not unit_name or shutil.which('systemctl') is None:
        return None
    try:
        proc = subprocess.run(
            ['systemctl', 'show', '--property=LoadState,ActiveState', '--', unit_name],
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        )
        fields = dict(line.split('=', 1) for line in proc.stdout.splitlines() if '=' in line)
        if proc.returncode == 0 and fields.get('LoadState') == 'loaded':
            return fields.get('ActiveState')
        return None
    except (OSError, subprocess.TimeoutExpired) as exc:
        logging.warning('Collector unit check failed: %s', exc)
        return None


class HealthMonitor:
    """Collects and caches Raspberry Pi OS health and service status with fault isolation."""

    def __init__(
        self,
        database=None,
        *,
        interval_seconds=DEFAULT_HEALTH_INTERVAL_S,
        stale_after_seconds=None,
        collector_stale_seconds=DEFAULT_COLLECTOR_STALE_S,
        clock=None,
        monotonic=time.monotonic,
        thermal_path=THERMAL_ZONE_PATH,
        meminfo_path=MEMINFO_PATH,
        uptime_path=UPTIME_PATH,
        stat_path=PROC_STAT_PATH,
        disk_path=None,
        heartbeat_path=None,
        collector_unit=None,
        mqtt_config=None,
    ):
        self.db = database
        self.interval_seconds = float(interval_seconds)
        self.stale_after_seconds = (
            float(stale_after_seconds)
            if stale_after_seconds is not None
            else max(30.0, self.interval_seconds * DEFAULT_STALE_MULTIPLIER)
        )
        self.collector_stale_seconds = float(collector_stale_seconds)
        if not all(math.isfinite(value) and value > 0 for value in
                   (self.interval_seconds, self.stale_after_seconds, self.collector_stale_seconds)):
            raise ValueError('Health intervals and thresholds must be finite and positive')
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.monotonic = monotonic
        self.thermal_path = Path(thermal_path)
        self.meminfo_path = Path(meminfo_path)
        self.uptime_path = Path(uptime_path)
        self.stat_path = Path(stat_path)
        if disk_path is not None:
            self.disk_path = Path(disk_path)
        elif database is not None:
            self.disk_path = Path(database.path).parent
        else:
            self.disk_path = Path('/')

        if heartbeat_path is not None:
            self.heartbeat_path = Path(heartbeat_path)
        elif os.getenv('NATUREPATH_COLLECTOR_HEARTBEAT'):
            self.heartbeat_path = Path(os.environ['NATUREPATH_COLLECTOR_HEARTBEAT'])
        elif database is not None:
            self.heartbeat_path = Path(f'{database.path.resolve()}.{database.mode}.heartbeat.json')
        else:
            self.heartbeat_path = Path('data/collector-health.json')

        if database is not None:
            db_path = str(database.path.resolve())
            if str(self.heartbeat_path.resolve()) in {db_path + suffix for suffix in ('', '-wal', '-shm', '-journal')}:
                raise ValueError('Heartbeat path overlaps SQLite storage')
        self.collector_unit = collector_unit if collector_unit is not None else os.getenv('NATUREPATH_COLLECTOR_UNIT')
        self.mqtt_config = mqtt_config if mqtt_config is not None else self._mqtt_from_env()

        self._lock = threading.Lock()
        self._last_mono = None
        self._cached_payload = None
        self._prev_cpu_totals = None
        self._last_heartbeat = None
        self._last_write_ok = None

    @staticmethod
    def _mqtt_from_env():
        try:
            broker = broker_from_env()
        except ValueError as exc:
            logging.warning('MQTT monitoring configuration unavailable: %s', exc)
            return {'enabled': None}
        if broker is None:
            return {'enabled': False}
        return {'enabled': True, 'host': broker[0], 'port': broker[1]}

    @classmethod
    def from_env(cls, database=None, clock=None):
        interval = float(os.getenv('NATUREPATH_HEALTH_INTERVAL_SECONDS', DEFAULT_HEALTH_INTERVAL_S))
        stale_env = os.getenv('NATUREPATH_HEALTH_STALE_SECONDS')
        stale_after = float(stale_env) if stale_env is not None else None
        collector_stale = float(os.getenv('NATUREPATH_COLLECTOR_STALE_SECONDS', DEFAULT_COLLECTOR_STALE_S))
        return cls(
            database,
            interval_seconds=interval,
            stale_after_seconds=stale_after,
            collector_stale_seconds=collector_stale,
            clock=clock,
        )

    def _safe_metric(self, reader, now_iso):
        try:
            data = reader()
            data.setdefault('collected_at', now_iso)
            data.setdefault('stale', False)
            return data
        except Exception as exc:
            logging.warning('Health metric unavailable: %s', exc)
            return {
                'available': False,
                'status': 'unavailable',
                'error': f'{type(exc).__name__}: {exc}',
                'collected_at': now_iso,
                'stale': False,
            }

    def _heartbeat(self, now):
        try:
            data = json.loads(self.heartbeat_path.read_text(encoding='utf-8'))
            if (data['database'] != str(self.db.path.resolve()) or data['mode'] != self.db.mode
                    or not isinstance(data['node_id'], str) or not data['node_id'].strip()
                    or type(data['write_ok']) is not bool):
                raise ValueError('Invalid heartbeat identity or outcome')
            acquired = datetime.fromisoformat(data['timestamp'])
            recorded = datetime.fromisoformat(data['recorded_at'])
            if not acquired <= recorded <= now:
                raise ValueError('Invalid heartbeat timestamps')
            return data
        except FileNotFoundError:
            return None
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            logging.warning('Ignoring collector heartbeat: %s', exc)
            return None

    def _station_services(self, now, checked_at):
        sqlite = dict(status='unavailable', readable=False, persistence_status='unavailable',
                      last_persisted_at=None, checked_at=checked_at)
        sample = {}
        if self.db is not None:
            try:
                records = cycles(self.db, limit=1)
                sqlite['readable'] = True
                if records:
                    sample = records[0]['sample']
                    sqlite['last_persisted_at'] = sample['timestamp']
            except (OSError, ValueError, sqlite3.Error) as exc:
                logging.warning('SQLite health read failed: %s', exc)
        heartbeat = self._heartbeat(now) if self.db is not None else None

        def age(record):
            try:
                seconds = (now - datetime.fromisoformat(record['timestamp'])).total_seconds()
                return seconds if seconds >= 0 else None
            except (TypeError, KeyError, ValueError):
                return None

        persisted_age = age(sample)
        if persisted_age is not None:
            sqlite['persistence_status'] = ('operational' if persisted_age <= self.collector_stale_seconds
                                            else 'stale')
        activity = sample
        age_seconds = persisted_age
        if heartbeat:
            hb_age = age(heartbeat)
            if persisted_age is None or hb_age <= persisted_age:
                activity, age_seconds = heartbeat, hb_age
                if not heartbeat['write_ok']:
                    sqlite['persistence_status'] = 'unavailable'
        if sqlite['readable']:
            sqlite['status'] = sqlite['persistence_status']

        unit = _systemd_unit_state(self.collector_unit)
        process = 'unavailable'
        if unit in ('active', 'reloading'):
            process = 'running'
        elif unit in ('inactive', 'failed', 'deactivating'):
            process = 'stopped'
        acquisition = 'unavailable' if age_seconds is None else (
            'operational' if age_seconds <= self.collector_stale_seconds else 'stale')
        collector = dict(status=process, available=process == 'running', acquisition_status=acquisition,
                         systemd_state=unit, node_id=activity.get('node_id'),
                         last_cycle_at=activity.get('timestamp') if age_seconds is not None else None,
                         age_seconds=age_seconds, stale=acquisition == 'stale', checked_at=checked_at)
        return collector, sqlite

    def _publisher_status(self):
        path = os.getenv('NATUREPATH_PUBLISHER_STATUS_FILE')
        if not path:
            return 'unknown'
        try:
            report = json.loads(Path(path).read_text(encoding='utf-8'))
            state = report['state']
            age = self.clock().timestamp() - report['timestamp']
            limit = max(15, 3 * float(os.getenv('NATUREPATH_INTERVAL', '5')))
            if not 0 <= age <= limit:
                return 'stale'
            if state in ('connected', 'publishing', 'failed', 'disconnected'):
                return state
        except (OSError, KeyError, TypeError, ValueError):
            pass
        return 'unknown'

    def _check_mqtt(self, now_iso):
        cfg = self.mqtt_config or {'enabled': False}
        if cfg.get('enabled') is None:
            return dict(enabled=None, status='unavailable', publisher_status='unknown', checked_at=now_iso)
        if not cfg['enabled']:
            return {
                'enabled': False,
                'status': 'disabled',
                'publisher_status': 'disabled',
                'checked_at': now_iso,
            }

        host = cfg.get('host', '127.0.0.1')
        port = int(cfg.get('port', 1883))
        try:
            if os.getenv('NATUREPATH_PUBLISHER_STATUS_FILE'):
                probe_broker(host, port)
            else:
                with socket.create_connection((host, port), timeout=0.4):
                    pass
            return {
                'enabled': True,
                'status': 'reachable',
                'publisher_status': self._publisher_status(),
                'broker': f'{host}:{port}',
                'checked_at': now_iso,
            }
        except (OSError, ImportError, ValueError) as exc:
            logging.warning('MQTT broker unreachable: %s', exc)
            return {
                'enabled': True,
                'status': 'unavailable',
                'broker': f'{host}:{port}',
                'publisher_status': self._publisher_status(),
                'error': f'{type(exc).__name__}: {exc}',
                'checked_at': now_iso,
            }

    def record_collector_heartbeat(self, sample, *, write_ok):
        """SQLite records healthy cycles. Use the sidecar on failure and once on recovery."""
        if write_ok and self._last_write_ok is not False:
            return
        now = self.monotonic()
        cadence = min(self.interval_seconds, self.collector_stale_seconds / 2)
        if (self._last_heartbeat is not None and now - self._last_heartbeat < cadence
                and self._last_write_ok == write_ok):
            return
        self._last_heartbeat, self._last_write_ok = now, write_ok
        self.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
        payload = dict(node_id=sample['node_id'], mode=sample['mode'], write_ok=write_ok,
                       database=str(self.db.path.resolve()), timestamp=sample['timestamp'],
                       recorded_at=self.clock().isoformat())
        tmp_path = self.heartbeat_path.with_name(f'{self.heartbeat_path.name}.{os.getpid()}.tmp')
        tmp_path.write_text(json.dumps(payload), encoding='utf-8')
        tmp_path.replace(self.heartbeat_path)

    def snapshot(self, *, force=False):
        """Return current or cached device health metrics with staleness metadata."""
        with self._lock:
            now_mono = self.monotonic()
            now_dt = self.clock()
            now_iso = now_dt.isoformat()

            if (
                not force
                and self._cached_payload is not None
                and self._last_mono is not None
                and (now_mono - self._last_mono) < self.interval_seconds
            ):
                cached = json.loads(json.dumps(self._cached_payload))
                age = max(0.0, now_mono - self._last_mono)
                is_stale = age > self.stale_after_seconds
                cached['cached'] = True
                cached['age_seconds'] = round(age, 2)
                cached['stale'] = is_stale
                if is_stale:
                    cached['status'] = 'stale'
                    for metric in cached['metrics'].values():
                        metric['stale'] = True
                return cached

            cpu_temp = self._safe_metric(lambda: read_cpu_temperature(self.thermal_path), now_iso)

            def _cpu_load_reader():
                reading, next_totals = read_cpu_load(self._prev_cpu_totals, self.stat_path)
                self._prev_cpu_totals = next_totals
                return reading

            cpu_load = self._safe_metric(_cpu_load_reader, now_iso)
            memory = self._safe_metric(lambda: read_memory(self.meminfo_path), now_iso)
            disk = self._safe_metric(lambda: read_disk(self.disk_path), now_iso)
            uptime = self._safe_metric(lambda: read_uptime(self.uptime_path), now_iso)

            collector, sqlite = self._station_services(now_dt, now_iso)
            services = {
                'collector': collector,
                'sqlite': sqlite,
                'api': {
                    'status': 'running',
                    'available': True,
                    'pid': os.getpid(),
                    'checked_at': now_iso,
                },
                'mqtt': self._check_mqtt(now_iso),
            }

            os_metrics = (cpu_temp, cpu_load, memory, disk, uptime)
            available_os = sum(1 for item in os_metrics if item.get('available'))
            collector_ok = (collector['status'] == 'running' and collector['acquisition_status'] == 'operational'
                            and sqlite['status'] == 'operational')
            mqtt_service = services['mqtt']
            mqtt_ok = mqtt_service['status'] == 'disabled' or (
                mqtt_service['status'] == 'reachable' and mqtt_service['publisher_status']
                not in ('failed', 'disconnected', 'stale'))

            if available_os == 0:
                overall = 'unavailable'
            elif available_os == len(os_metrics) and collector_ok and mqtt_ok:
                overall = 'ok'
            else:
                overall = 'degraded'

            payload = {
                'mode': self.db.mode if self.db is not None else 'unknown',
                'status': overall,
                'stale': False,
                'cached': False,
                'collected_at': now_iso,
                'age_seconds': 0.0,
                'interval_seconds': self.interval_seconds,
                'stale_after_seconds': self.stale_after_seconds,
                'metrics': {
                    'cpu_temperature': cpu_temp,
                    'cpu_load': cpu_load,
                    'memory': memory,
                    'disk': disk,
                    'uptime': uptime,
                },
                'services': services,
            }
            self._cached_payload = payload
            self._last_mono = now_mono
            return json.loads(json.dumps(payload))


def configured_monitor(database, clock=None):
    try:
        return HealthMonitor.from_env(database, clock=clock)
    except Exception as exc:
        logging.warning('Device health initialization failed: %s', exc)
        return None


def safe_collect_health(monitor, *, force=False, mode='unknown'):
    """Collect device health without ever propagating exceptions to callers."""
    try:
        if monitor is None:
            raise ValueError('Health monitor unavailable')
        return monitor.snapshot(force=force)
    except Exception as exc:
        logging.warning('Device health collection failed: %s', exc)
        now_iso = datetime.now(timezone.utc).isoformat()
        return {
            'mode': getattr(getattr(monitor, 'db', None), 'mode', mode),
            'status': 'unavailable',
            'stale': True,
            'cached': False,
            'collected_at': now_iso,
            'age_seconds': None,
            'interval_seconds': getattr(monitor, 'interval_seconds', None),
            'stale_after_seconds': getattr(monitor, 'stale_after_seconds', None),
            'error': f'{type(exc).__name__}: {exc}',
            'metrics': {
                'cpu_temperature': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'cpu_load': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'memory': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'disk': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'uptime': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
            },
            'services': {
                'collector': dict(status='unavailable', available=False, acquisition_status='unavailable',
                                  systemd_state=None, node_id=None, last_cycle_at=None, age_seconds=None,
                                  stale=False, checked_at=now_iso),
                'api': {'status': 'running', 'available': True, 'checked_at': now_iso},
                'sqlite': dict(status='unavailable', readable=None, persistence_status='unavailable',
                               last_persisted_at=None, checked_at=now_iso),
                'mqtt': dict(enabled=None, status='unavailable', publisher_status='unknown', checked_at=now_iso),
            },
        }