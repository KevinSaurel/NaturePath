"""On-demand Open-Meteo context for the station API."""
import json
import os
import threading
import time
from datetime import datetime
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import urlopen

from .sample import UNITS, finite, utc

VARIABLES = {'temperature_c': 'temperature_2m', 'humidity_pct': 'relative_humidity_2m'}


def fetch_current(coordinates, timeout):
    query = urlencode(dict(latitude=coordinates[0], longitude=coordinates[1],
                           current=','.join(VARIABLES.values()), timeformat='unixtime'))
    with urlopen('https://api.open-meteo.com/v1/forecast?' + query, timeout=timeout) as response:
        return json.load(response)


class WeatherCache:
    def __init__(self, clock, fetch=fetch_current, monotonic=time.monotonic):
        self.clock = clock
        self.fetch = fetch
        self.monotonic = monotonic
        self.coordinates = None
        self.status = 'unconfigured'
        self.lock = threading.Lock()
        self.pending = False
        self.next_attempt = 0
        self.backoff = 5
        self.values = {}
        self.observed = 0
        try:
            lat = float(os.environ['NATUREPATH_LATITUDE'])
            lon = float(os.environ['NATUREPATH_LONGITUDE'])
            self.refresh = int(os.getenv('NATUREPATH_WEATHER_REFRESH_S', '900'))
            self.timeout = float(os.getenv('NATUREPATH_WEATHER_TIMEOUT_S', '3'))
            if (-90 <= lat <= 90 and -180 <= lon <= 180 and 1 <= self.refresh <= 86400
                    and 0 < self.timeout <= 30):
                self.coordinates = (lat, lon)
                self.status = 'idle'
        except (KeyError, ValueError):
            pass

    def _refresh(self):
        try:
            payload = self.fetch(self.coordinates, self.timeout)
            current, units = payload['current'], payload['current_units']
            observed = current['time']
            if (units['time'] != 'unixtime' or not finite(observed)
                    or not 0 <= self.clock().timestamp() - observed < self.refresh):
                raise ValueError('Invalid weather time')
            values = {}
            for field, variable in VARIABLES.items():
                value = current.get(variable)
                expected_unit = '°C' if field == 'temperature_c' else '%'
                if (units.get(variable) == expected_unit and finite(value)
                        and (value >= -273.15 if field == 'temperature_c' else 0 <= value <= 100)):
                    values[field] = value
            if not values:
                raise ValueError('No valid weather fields')
        except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            with self.lock:
                self.status = 'failed'
                self.next_attempt = self.monotonic() + min(self.backoff, self.refresh)
                self.backoff = min(300, self.backoff * 2)
                self.pending = False
            return
        with self.lock:
            self.values = values
            self.observed = observed
            self.status = 'available'
            self.backoff = 5
            self.pending = False
            self.next_attempt = self.monotonic() + max(1, observed + self.refresh - self.clock().timestamp())

    def lookup(self, now):
        with self.lock:
            if self.coordinates is None:
                return {}, None, self.status
            fresh = 0 <= now - self.observed < self.refresh
            if not self.pending and self.monotonic() >= self.next_attempt:
                self.pending = True
                threading.Thread(target=self._refresh, daemon=True).start()
            return (self.values if fresh else {}, utc(self.observed) if fresh else None,
                    'pending' if self.pending else self.status)


def effective_environment(sample, now, weather):
    reading = sample['sensors'].get('environment', {})
    measured = reading.get('measured_at')
    age = now - datetime.fromisoformat(measured).timestamp() if measured else None
    local_fresh = age is not None and 0 <= age <= reading['max_age_s']
    values = reading.get('values', {})
    # The v1 envelope marks the whole pair invalid if one field is missing.
    partial = reading.get('quality') == 'invalid' and None in values.values()
    fields = {}
    missing = []
    for field, unit in UNITS['environment'].items():
        value = values.get(field)
        maximum = 50 if field == 'temperature_c' else 100
        if local_fresh and (reading.get('valid') or partial) and finite(value) and 0 <= value <= maximum:
            fields[field] = dict(value=value, unit=unit, source='local', observed_at=measured,
                                 fresh=True, fallback=False)
        else:
            missing.append(field)
            fields[field] = dict(value=None, unit=unit, source='unavailable', observed_at=None,
                                 fresh=False, fallback=False)
    status = 'not_needed'
    if missing:
        estimates, timestamp, status = weather.lookup(now)
        for field in missing:
            if field in estimates:
                fields[field].update(value=estimates[field], source='open_meteo', observed_at=timestamp,
                                     fresh=True, fallback=True)
    quality = 'stale' if reading.get('valid') and not local_fresh else reading.get('quality', 'missing')
    return dict(mode=sample['mode'], sample_id=sample['sample_id'], local_quality=quality,
                local_error=reading.get('error'), weather_status=status, measurements=fields)
