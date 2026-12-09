"""Raspberry Pi device health and station service telemetry with fault isolation."""
import json
import logging
import os
import shutil
import socket
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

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
    celsius = raw_value / 1000.0 if raw_value > 200 else raw_value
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
    ticks = [int(value) for value in parts[1:]]
    idle = ticks[3] + (ticks[4] if len(ticks) > 4 else 0)
    return idle, sum(ticks)


def read_cpu_load(prev_totals=None, stat_path=PROC_STAT_PATH):
    """Read 1m/5m/15m load averages and CPU utilisation percentage."""
    load_1m, load_5m, load_15m = os.getloadavg()
    cpu_count = os.cpu_count() or 1
    cpu_percent = None
    next_totals = prev_totals

    try:
        current_totals = read_proc_stat_totals(stat_path)
        next_totals = current_totals
        if prev_totals is not None:
            idle_delta = current_totals[0] - prev_totals[0]
            total_delta = current_totals[1] - prev_totals[1]
            if total_delta > 0:
                busy_ratio = max(0.0, min(1.0, 1.0 - (idle_delta / total_delta)))
                cpu_percent = round(busy_ratio * 100.0, 1)
    except Exception:
        pass

    if cpu_percent is None:
        cpu_percent = round(min(100.0, max(0.0, (load_1m / cpu_count) * 100.0)), 1)

    return {
        'available': True,
        'status': 'ok',
        'cpu_percent': cpu_percent,
        'unit': '%',
        'load_1m': round(load_1m, 2),
        'load_5m': round(load_5m, 2),
        'load_15m': round(load_15m, 2),
        'cpu_count': cpu_count,
    }, next_totals


def read_memory(meminfo_path=MEMINFO_PATH):
    """Parse /proc/meminfo and return RAM usage in MB and percent."""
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
        'unit': 'MB',
    }


def read_disk(disk_path=Path('/')):
    """Read filesystem usage for the given path."""
    target = Path(disk_path)
    if not target.exists():
        target = Path('/')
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
        'unit': 'GB',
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
            ['systemctl', 'is-active', unit_name],
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        )
        state = (proc.stdout or proc.stderr or '').strip()
        return state or None
    except Exception:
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
        self.interval_seconds = max(0.0, float(interval_seconds))
        self.stale_after_seconds = (
            float(stale_after_seconds)
            if stale_after_seconds is not None
            else max(30.0, self.interval_seconds * DEFAULT_STALE_MULTIPLIER)
        )
        self.collector_stale_seconds = float(collector_stale_seconds)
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
            self.heartbeat_path = Path(database.path).parent / f'collector-health-{database.mode}.json'
        else:
            self.heartbeat_path = Path('data/collector-health.json')

        self.collector_unit = collector_unit if collector_unit is not None else os.getenv('NATUREPATH_COLLECTOR_UNIT')
        self.mqtt_config = mqtt_config if mqtt_config is not None else self._mqtt_from_env()

        self._lock = threading.Lock()
        self._last_mono = None
        self._cached_payload = None
        self._prev_cpu_totals = None

    @staticmethod
    def _mqtt_from_env():
        host = (
            os.getenv('NATUREPATH_MQTT_HOST')
            or os.getenv('NATUREPATH_MQTT_BROKER')
            or os.getenv('MQTT_HOST')
            or ''
        ).strip()
        enabled_flag = os.getenv('NATUREPATH_MQTT_ENABLED', '').strip().lower()
        enabled = bool(host) or enabled_flag in ('1', 'true', 'yes', 'on')
        port_raw = os.getenv('NATUREPATH_MQTT_PORT') or os.getenv('MQTT_PORT') or '1883'
        try:
            port = int(port_raw)
        except ValueError:
            port = 1883
        return {'enabled': enabled, 'host': host or '127.0.0.1', 'port': port}

    @classmethod
    def from_env(cls, database=None, clock=None):
        interval = float(os.getenv('NATUREPATH_HEALTH_INTERVAL_SECONDS', DEFAULT_HEALTH_INTERVAL_S))
        stale_env = os.getenv('NATUREPATH_HEALTH_STALE_SECONDS')
        stale_after = float(stale_env) if stale_env else None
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
            return {
                'available': False,
                'status': 'unavailable',
                'error': f'{type(exc).__name__}: {exc}',
                'collected_at': now_iso,
                'stale': False,
            }

    def _check_collector(self, now_dt, now_iso):
        latest_cycle_at = None
        node_id = None
        age_seconds = None
        db_error = None

        if self.db is not None:
            try:
                latest = cycles(self.db, limit=1)
                if latest:
                    sample = latest[0].get('sample', {})
                    latest_cycle_at = sample.get('timestamp')
                    node_id = sample.get('node_id')
                    if latest_cycle_at:
                        dt = datetime.fromisoformat(latest_cycle_at)
                        age_seconds = round(max(0.0, (now_dt - dt).total_seconds()), 1)
            except (sqlite3.Error, OSError, ValueError) as exc:
                db_error = f'{type(exc).__name__}: {exc}'

        heartbeat_data = None
        try:
            if self.heartbeat_path and self.heartbeat_path.exists():
                heartbeat_data = json.loads(self.heartbeat_path.read_text(encoding='utf-8'))
        except Exception:
            heartbeat_data = None

        if heartbeat_data and isinstance(heartbeat_data, dict):
            hb_ts = heartbeat_data.get('timestamp')
            if hb_ts:
                try:
                    hb_age = round(max(0.0, (now_dt - datetime.fromisoformat(hb_ts)).total_seconds()), 1)
                    if age_seconds is None or hb_age < age_seconds:
                        age_seconds = hb_age
                        latest_cycle_at = hb_ts
                        node_id = heartbeat_data.get('node_id') or node_id
                except ValueError:
                    pass

        unit_state = _systemd_unit_state(self.collector_unit)

        if db_error and age_seconds is None:
            status = 'unavailable'
        elif unit_state in ('failed', 'inactive', 'deactivating'):
            status = 'stopped'
        elif age_seconds is not None:
            status = 'running' if age_seconds <= self.collector_stale_seconds else 'stale'
        elif unit_state == 'active':
            status = 'running'
        else:
            status = 'no_samples'

        result = {
            'status': status,
            'available': status not in ('unavailable',),
            'node_id': node_id,
            'last_cycle_at': latest_cycle_at,
            'age_seconds': age_seconds,
            'stale': status == 'stale',
            'checked_at': now_iso,
        }
        if unit_state is not None:
            result['systemd_state'] = unit_state
        if db_error:
            result['error'] = db_error
        return result

    def _check_mqtt(self, now_iso):
        cfg = self.mqtt_config or {'enabled': False}
        if not cfg.get('enabled'):
            return {
                'enabled': False,
                'status': 'disabled',
                'checked_at': now_iso,
            }

        host = cfg.get('host', '127.0.0.1')
        port = int(cfg.get('port', 1883))
        try:
            with socket.create_connection((host, port), timeout=0.4):
                pass
            return {
                'enabled': True,
                'status': 'connected',
                'broker': f'{host}:{port}',
                'checked_at': now_iso,
            }
        except OSError as exc:
            return {
                'enabled': True,
                'status': 'unavailable',
                'broker': f'{host}:{port}',
                'error': f'{type(exc).__name__}: {exc}',
                'checked_at': now_iso,
            }

    def record_collector_heartbeat(self, sample, *, status='running', error=None):
        """Write lightweight collector heartbeat metadata without ever raising."""
        try:
            if not self.heartbeat_path:
                return
            self.heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                'status': status,
                'node_id': sample.get('node_id'),
                'mode': sample.get('mode'),
                'timestamp': sample.get('timestamp'),
                'recorded_at': self.clock().isoformat(),
            }
            if error:
                payload['error'] = str(error)
            tmp_path = self.heartbeat_path.with_suffix('.tmp')
            tmp_path.write_text(json.dumps(payload, separators=(',', ':')), encoding='utf-8')
            tmp_path.replace(self.heartbeat_path)
        except Exception as exc:
            logging.debug('Collector heartbeat skipped: %s', exc)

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

            services = {
                'collector': self._check_collector(now_dt, now_iso),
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
            collector_ok = services['collector']['status'] in ('running', 'no_samples')
            mqtt_ok = (not services['mqtt']['enabled']) or services['mqtt']['status'] == 'connected'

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


def safe_collect_health(monitor, *, force=False):
    """Collect device health without ever propagating exceptions to callers."""
    try:
        return monitor.snapshot(force=force)
    except Exception as exc:
        logging.warning('Device health collection failed: %s', exc)
        now_iso = datetime.now(timezone.utc).isoformat()
        return {
            'mode': getattr(getattr(monitor, 'db', None), 'mode', 'unknown'),
            'status': 'unavailable',
            'stale': True,
            'cached': False,
            'collected_at': now_iso,
            'age_seconds': None,
            'interval_seconds': getattr(monitor, 'interval_seconds', DEFAULT_HEALTH_INTERVAL_S),
            'stale_after_seconds': getattr(monitor, 'stale_after_seconds', 30.0),
            'error': f'{type(exc).__name__}: {exc}',
            'metrics': {
                'cpu_temperature': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'cpu_load': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'memory': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'disk': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
                'uptime': {'available': False, 'status': 'unavailable', 'collected_at': now_iso},
            },
            'services': {
                'collector': {'status': 'unavailable', 'available': False, 'checked_at': now_iso},
                'api': {'status': 'running', 'available': True, 'checked_at': now_iso},
                'mqtt': {'enabled': False, 'status': 'unavailable', 'checked_at': now_iso},
            },
        }