(() => {
  'use strict';

  const API_BASE = '/api/v1';
  const MAX_CYCLES = 100;
  const POLL_INTERVAL_MS = 5000;
  const state = {
    status: null,
    measurements: null,
    history: null,
    health: null,
    analytics: null,
    environment: null,
    noSamples: false,
    connection: 'loading',
    lastSuccessAt: null,
  };
  let refreshInFlight = false;

  const sensorMeta = {
    moisture: {label: 'Soil moisture', fields: ['raw', 'millivolts']},
    water: {label: 'Water', fields: ['raw', 'millivolts']},
    environment: {label: 'Ambient environment (DHT11)', fields: ['temperature_c', 'humidity_pct']},
    accelerometer: {label: 'Accelerometer', fields: ['tilt_deg', 'x_g', 'y_g', 'z_g']},
    button: {label: 'Visitor button', fields: ['pressed']},
  };

  const $ = (id) => document.getElementById(id);

  class ApiError extends Error {
    constructor(message, details = {}) {
      super(message);
      this.name = 'ApiError';
      Object.assign(this, details);
    }
  }

  function setText(id, value) {
    const element = $(id);
    if (element) element.textContent = value;
  }

  function formatTime(value) {
    if (!value) return '—';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString(undefined, {dateStyle: 'medium', timeStyle: 'medium'});
  }

  function formatAge(value) {
    if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) return 'age unavailable';
    if (value < 1) return 'less than 1 s old';
    return `${Math.round(value)} s old`;
  }

  function formatValue(value) {
    if (value === null || value === undefined) return '—';
    if (typeof value === 'boolean') return value ? 'Pressed' : 'Not pressed';
    if (typeof value === 'number') {
      if (!Number.isFinite(value)) return 'Invalid';
      return Number.isInteger(value) ? String(value) : value.toFixed(2);
    }
    return String(value);
  }

  function formatState(value) {
    return String(value || 'unavailable').replaceAll('_', ' ').toUpperCase();
  }

  function safeClass(value) {
    return String(value || 'unavailable').replace(/[^a-z0-9_-]/gi, '-').toLowerCase();
  }

  function setMode(mode) {
    const element = $('mode-indicator');
    if (!element) return;
    const knownMode = mode === 'hardware' || mode === 'simulation' ? mode : 'unknown';
    element.className = `mode-badge ${knownMode}`;
    element.textContent = knownMode === 'hardware'
      ? 'HARDWARE · LIVE'
      : knownMode === 'simulation' ? 'SIMULATION · NO HARDWARE' : 'MODE UNKNOWN';
  }

  function setConnection(connection, label) {
    state.connection = connection;
    const indicator = $('connection-indicator');
    if (indicator) {
      indicator.className = `connection-badge ${connection}`;
      indicator.textContent = label;
    }
  }

  function showMessage(message, type = '') {
    const element = $('global-message');
    if (!element) return;
    element.hidden = !message;
    element.className = `message ${type}`.trim();
    element.textContent = message || '';
  }

  async function getJson(path) {
    let response;
    try {
      response = await fetch(`${API_BASE}${path}`, {
        cache: 'no-store',
        headers: {Accept: 'application/json'},
      });
    } catch (error) {
      throw new ApiError('Network error: the station API cannot be reached.', {kind: 'network', cause: error});
    }
    let data = {};
    try {
      data = await response.json();
    } catch (error) {
      throw new ApiError(`The station API returned invalid JSON (HTTP ${response.status}).`, {
        kind: 'api', status: response.status, cause: error,
      });
    }
    if (!response.ok) {
      throw new ApiError(data?.error?.message || `Station API error (HTTP ${response.status}).`, {
        kind: 'api', status: response.status, code: data?.error?.code, data,
      });
    }
    return data;
  }

  function isNoSamples(error) {
    return error instanceof ApiError && error.code === 'no_samples';
  }

  function applyMode() {
    setMode(
      state.status?.mode
      || state.measurements?.mode
      || state.history?.mode
      || state.health?.mode
      || state.analytics?.mode
    );
  }

  function setBadge(element, value, label = formatState(value)) {
    if (!element) return;
    element.className = `state-badge ${safeClass(value)}`;
    element.textContent = label;
  }

  function renderReasons(classification) {
    const list = $('classification-reasons');
    if (!list) return;
    const reasons = Array.isArray(classification?.reason_codes) ? classification.reason_codes : [];
    list.replaceChildren();
    if (!reasons.length) {
      const item = document.createElement('li');
      item.className = 'muted-tag';
      item.textContent = classification ? 'No reason codes returned.' : 'Unavailable';
      list.append(item);
      return;
    }
    for (const reason of reasons) {
      const item = document.createElement('li');
      item.textContent = String(reason).replaceAll('_', ' ');
      list.append(item);
    }
  }

  function renderClassification() {
    const status = state.status;
    const classification = status?.stale ? status.last_known : status?.current;
    const classificationState = classification?.state || status?.state || 'unavailable';
    const expired = Boolean(status?.stale && status?.last_known);
    setBadge($('classification-state'), classificationState);
    setText('classification-score', classification?.score ?? status?.score ?? '—');
    setText(
      'classification-note',
      expired
        ? 'Current data expired; showing the last known classification.'
        : classification
          ? 'Classification is based on the latest persisted acquisition cycle.'
          : state.noSamples
            ? 'The API is online, but no persisted classification exists yet.'
            : 'No current classification is available.',
    );
    setText('classification-time', formatTime(classification?.evaluated_at || classification?.sample_timestamp));
    setText('classification-valid-until', formatTime(classification?.valid_until));
    renderReasons(classification);
  }

  function renderHealth() {
    const health = state.health;
    const metrics = health?.metrics || {};
    const services = health?.services || {};

    if (!health) {
      setBadge($('health-state'), 'unavailable');
      setText('device-cpu-temp', 'Unavailable');
      setText('device-cpu-load', 'Unavailable');
      setText('device-memory', 'Unavailable');
      setText('device-disk', 'Unavailable');
      setText('device-uptime', 'Unavailable');
      setText('service-collector', 'Unavailable');
      setText('service-api', 'Unavailable');
      setText('service-mqtt', 'Unavailable');
      setText('health-metrics', 'Unavailable');
    } else {
      const badgeState = health.stale ? 'stale' : health.status;
      setBadge($('health-state'), badgeState);

      const cpuTemp = metrics.cpu_temperature;
      setText(
        'device-cpu-temp',
        cpuTemp?.available ? `${cpuTemp.celsius.toFixed(1)} ${cpuTemp.unit || '°C'}` : 'Unavailable',
      );

      const cpuLoad = metrics.cpu_load;
      setText(
        'device-cpu-load',
        cpuLoad?.available
          ? `${cpuLoad.cpu_percent.toFixed(1)}% (load ${cpuLoad.load_1m} / ${cpuLoad.load_5m} / ${cpuLoad.load_15m})`
          : 'Unavailable',
      );

      const memory = metrics.memory;
      setText(
        'device-memory',
        memory?.available
          ? `${memory.used_mb} / ${memory.total_mb} ${memory.unit || 'MB'} (${memory.used_percent}%)`
          : 'Unavailable',
      );

      const disk = metrics.disk;
      setText(
        'device-disk',
        disk?.available
          ? `${disk.used_gb} / ${disk.total_gb} ${disk.unit || 'GB'} (${disk.used_percent}%)`
          : 'Unavailable',
      );

      const uptime = metrics.uptime;
      setText('device-uptime', uptime?.available ? uptime.uptime_formatted : 'Unavailable');

      const collector = services.collector;
      if (collector) {
        const ageSuffix = typeof collector.age_seconds === 'number' ? ` (${formatAge(collector.age_seconds)})` : '';
        setText('service-collector', `${formatState(collector.status)}${ageSuffix}`);
      } else {
        setText('service-collector', 'Unavailable');
      }

      const apiSvc = services.api;
      setText('service-api', apiSvc ? formatState(apiSvc.status) : 'Unavailable');

      const mqttSvc = services.mqtt;
      if (!mqttSvc) {
        setText('service-mqtt', 'Unavailable');
      } else if (!mqttSvc.enabled) {
        setText('service-mqtt', 'DISABLED');
      } else {
        setText('service-mqtt', `${formatState(mqttSvc.status)} (${mqttSvc.broker || ''})`);
      }

      const staleTag = health.stale ? ' · STALE' : '';
      setText('health-metrics', `${formatTime(health.collected_at)}${staleTag}`);
    }

    const latestSample = state.measurements;
    setText('node-id', latestSample?.node_id || services.collector?.node_id || 'Unavailable');
    setText('latest-acquisition', latestSample?.timestamp ? formatTime(latestSample.timestamp) : 'No persisted sample');
    setText('api-refresh', state.lastSuccessAt ? formatTime(state.lastSuccessAt) : 'Waiting…');
  }

  function readingQuality(reading) {
    if (!reading) return {key: 'missing', label: 'Missing'};
    if (reading.stale_now || reading.quality === 'stale') return {key: 'stale', label: 'Stale'};
    if (reading.quality === 'missing' || reading.valid !== true) {
      return {key: reading.quality === 'invalid' ? 'invalid' : 'missing', label: reading.quality || 'Missing'};
    }
    return {key: 'fresh', label: 'Fresh'};
  }

  function renderSensorCard(name, reading) {
    const meta = sensorMeta[name];
    const card = document.createElement('article');
    card.className = 'sensor-card';

    const header = document.createElement('div');
    header.className = 'sensor-card-header';
    const title = document.createElement('h3');
    title.textContent = meta.label;
    const quality = readingQuality(reading);
    const badge = document.createElement('span');
    badge.className = `quality-pill ${quality.key}`;
    badge.textContent = quality.label;
    header.append(title, badge);
    card.append(header);

    const values = document.createElement('div');
    values.className = 'sensor-values';
    const sourceValues = reading?.values || {};
    const units = reading?.units || {};
    for (const field of meta.fields) {
      const row = document.createElement('div');
      row.className = 'sensor-row';
      const label = document.createElement('span');
      label.textContent = field.replaceAll('_', ' ');
      const val = document.createElement('strong');
      const unitText = units[field] ? ` ${units[field]}` : '';
      val.textContent = `${formatValue(sourceValues[field])}${unitText}`;
      row.append(label, val);
      values.append(row);
    }
    card.append(values);
    return card;
  }

  function renderMeasurements() {
    const grid = $('readings-grid');
    if (!grid) return;
    const sample = state.measurements;
    if (!sample) {
      setText('readings-timestamp', 'No persisted sample');
      grid.replaceChildren();
      const empty = document.createElement('p');
      empty.className = 'empty-state';
      empty.textContent = state.noSamples
        ? 'No persisted samples exist yet.'
        : 'Sensor readings are currently unavailable.';
      grid.append(empty);
      return;
    }
    setText('readings-timestamp', `Sampled ${formatTime(sample.timestamp)}`);
    grid.replaceChildren();
    const sensors = sample.sensors || {};
    for (const name of Object.keys(sensorMeta)) {
      grid.append(renderSensorCard(name, sensors[name]));
    }
  }

  function renderHistoryChart(cyclesList) {
    const canvas = $('history-chart');
    const emptyEl = $('history-empty');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (!cyclesList.length) {
      if (emptyEl) emptyEl.hidden = false;
      return;
    }
    if (emptyEl) emptyEl.hidden = true;

    const ordered = [...cyclesList].reverse();
    const pad = {top: 18, right: 20, bottom: 26, left: 48};
    const w = canvas.width - pad.left - pad.right;
    const h = canvas.height - pad.top - pad.bottom;

    ctx.strokeStyle = '#d8e0d8';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i += 1) {
      const y = pad.top + (h * i) / 4;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(pad.left + w, y);
      ctx.stroke();
    }

    const extractSeries = (sensorName) => ordered.map((cycle) => {
      const r = cycle?.sample?.sensors?.[sensorName];
      const ok = r && r.valid === true && r.quality !== 'missing' && r.quality !== 'invalid';
      const val = ok ? r?.values?.raw : null;
      return typeof val === 'number' && Number.isFinite(val) ? val : null;
    });

    const moisture = extractSeries('moisture');
    const water = extractSeries('water');
    const allNums = [...moisture, ...water].filter((v) => v !== null);
    const minVal = allNums.length ? Math.min(0, ...allNums) : 0;
    const maxVal = allNums.length ? Math.max(4095, ...allNums) : 4095;
    const span = Math.max(1, maxVal - minVal);

    const xFor = (idx) => pad.left + (ordered.length === 1 ? w / 2 : (idx / (ordered.length - 1)) * w);
    const yFor = (val) => pad.top + h - ((val - minVal) / span) * h;

    const drawSeries = (series, color) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      let penDown = false;
      series.forEach((val, idx) => {
        const x = xFor(idx);
        if (val === null) {
          penDown = false;
          ctx.save();
          ctx.strokeStyle = '#b42318';
          ctx.lineWidth = 1.5;
          const yMiss = pad.top + h - 8;
          ctx.beginPath();
          ctx.moveTo(x - 3, yMiss - 3);
          ctx.lineTo(x + 3, yMiss + 3);
          ctx.moveTo(x + 3, yMiss - 3);
          ctx.lineTo(x - 3, yMiss + 3);
          ctx.stroke();
          ctx.restore();
          return;
        }
        const y = yFor(val);
        if (!penDown) {
          ctx.moveTo(x, y);
          penDown = true;
        } else {
          ctx.lineTo(x, y);
        }
      });
      ctx.stroke();
    };

    drawSeries(moisture, '#2f6f4e');
    drawSeries(water, '#1d5fa7');
  }

  function renderHistory() {
    const cyclesList = Array.isArray(state.history?.cycles) ? state.history.cycles : [];
    setText('history-count', `${cyclesList.length} / ${MAX_CYCLES} cycles`);
    renderHistoryChart(cyclesList);

    const qualityBox = $('history-quality');
    if (qualityBox) {
      const p = qualityBox.querySelector('p');
      if (p) {
        if (!cyclesList.length) {
          p.textContent = 'No acquisition cycles persisted in this mode yet.';
        } else {
          let invalidSensors = 0;
          for (const cycle of cyclesList) {
            const sensors = cycle?.sample?.sensors || {};
            for (const reading of Object.values(sensors)) {
              if (!reading || reading.valid !== true || reading.quality === 'missing' || reading.quality === 'invalid') {
                invalidSensors += 1;
              }
            }
          }
          p.textContent = invalidSensors === 0
            ? `All ${cyclesList.length} recent cycles contain valid sensor readings.`
            : `${invalidSensors} missing or invalid sensor readings detected across ${cyclesList.length} cycles.`;
        }
      }
    }
  }

  function renderAnalytics() {
    const analytics = state.analytics;
    const container = $('analytics-content');
    if (!container) return;

    if (!analytics) {
      setBadge($('analytics-state'), 'unavailable');
      setText('analytics-window-range', 'Window range: unavailable');
      container.replaceChildren();
      const empty = document.createElement('p');
      empty.className = 'empty-state';
      empty.textContent = 'Recent statistics are currently unavailable.';
      container.append(empty);
      return;
    }

    const statusLabel = `${analytics.window_status.toUpperCase()} · ${analytics.cycle_count}/${analytics.window_size}`;
    const badgeVariant = analytics.window_status === 'empty' ? 'unavailable' : 'good';
    setBadge($('analytics-state'), badgeVariant, statusLabel);

    const range = analytics.time_range || {};
    if (range.start && range.end) {
      setText(
        'analytics-window-range',
        `Window (${analytics.mode}): ${formatTime(range.start)} → ${formatTime(range.end)}`,
      );
    } else {
      setText('analytics-window-range', `Window (${analytics.mode}): no persisted cycles in window`);
    }

    const items = Array.isArray(analytics.items) ? analytics.items : [];
    const table = document.createElement('table');
    table.className = 'analytics-table';
    table.innerHTML = `
      <thead>
        <tr>
          <th>Measurement</th>
          <th>Mean</th>
          <th>Median</th>
          <th>Unit</th>
          <th>Valid samples</th>
        </tr>
      </thead>
      <tbody></tbody>
    `;
    const tbody = table.querySelector('tbody');

    for (const item of items) {
      const row = document.createElement('tr');
      const countText = `${item.valid_count} / ${item.total_cycles}`;
      row.innerHTML = `
        <td>${item.label}</td>
        <td><strong>${item.available ? formatValue(item.mean) : 'No valid data'}</strong></td>
        <td>${item.available ? formatValue(item.median) : '—'}</td>
        <td>${item.unit || '—'}</td>
        <td>${countText}</td>
      `;
      tbody.append(row);
    }

    container.replaceChildren(table);
  }

  function renderEnvironment() {
    const env = state.environment;
    if (!env) {
      setText('environment-status', state.noSamples ? 'Waiting for station samples…' : 'Ambient context unavailable.');
      setText('environment-temperature', '');
      setText('environment-humidity', '');
      return;
    }
    setText('environment-status', `Source: ${env.source || 'station'}`);
    setText(
      'environment-temperature',
      env.temperature_c !== null && env.temperature_c !== undefined
        ? `Ambient temperature: ${formatValue(env.temperature_c)} °C`
        : 'Ambient temperature: unavailable',
    );
    setText(
      'environment-humidity',
      env.humidity_pct !== null && env.humidity_pct !== undefined
        ? `Ambient humidity: ${formatValue(env.humidity_pct)} %`
        : 'Ambient humidity: unavailable',
    );
  }

  async function refresh() {
    if (refreshInFlight) return;
    refreshInFlight = true;
    try {
      const [statusRes, measurementsRes, historyRes, healthRes, analyticsRes, envRes] = await Promise.allSettled([
        getJson('/status'),
        getJson('/measurements'),
        getJson(`/history?limit=${MAX_CYCLES}`),
        getJson('/system/health'),
        getJson(`/analytics?limit=${MAX_CYCLES}`),
        getJson('/environment'),
      ]);

      state.status = statusRes.status === 'fulfilled' ? statusRes.value : null;
      state.measurements = measurementsRes.status === 'fulfilled' ? measurementsRes.value : null;
      state.history = historyRes.status === 'fulfilled' ? historyRes.value : null;
      state.health = healthRes.status === 'fulfilled' ? healthRes.value : null;
      state.analytics = analyticsRes.status === 'fulfilled' ? analyticsRes.value : null;
      state.environment = envRes.status === 'fulfilled' ? envRes.value : null;

      const anySuccess = [statusRes, measurementsRes, historyRes, healthRes, analyticsRes].some(
        (res) => res.status === 'fulfilled',
      );
      state.noSamples = statusRes.status === 'rejected' && isNoSamples(statusRes.reason);

      if (anySuccess) {
        state.lastSuccessAt = new Date().toISOString();
        setConnection('online', 'API ONLINE');
        setText('last-refresh', formatTime(state.lastSuccessAt));
        showMessage(
          state.noSamples ? 'Station API is online. Waiting for the first persisted acquisition cycle.' : '',
          state.noSamples ? 'info' : '',
        );
      } else {
        setConnection('offline', 'API OFFLINE');
        const firstErr = [healthRes, statusRes, measurementsRes].find((r) => r.status === 'rejected');
        showMessage(firstErr?.reason?.message || 'Unable to reach the station API.', 'error');
      }

      applyMode();
      renderClassification();
      renderHealth();
      renderMeasurements();
      renderHistory();
      renderAnalytics();
      renderEnvironment();
    } finally {
      refreshInFlight = false;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    refresh();
    window.setInterval(refresh, POLL_INTERVAL_MS);
  });
})();