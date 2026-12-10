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

  let expiryTimer;
  function renderClassification() {
    window.clearTimeout(expiryTimer);
    const status = state.status;
    const classification = status?.current || status?.last_known;
    const deadline = Date.parse(classification?.valid_until);
    const remaining = deadline - Date.now();
    const expired = status?.stale || remaining <= 0;
    if (!expired && Number.isFinite(remaining)) {
      expiryTimer = window.setTimeout(renderClassification, remaining + 1);
    }
    const current = expired ? null : status?.current;
    setBadge($('classification-state'), current?.state || 'unavailable');
    setText('classification-score', current?.score ?? '—');
    setText(
      'classification-note',
      expired
        ? `Current data expired; showing the last known classification. ${formatState(classification?.state)} · score ${classification?.score ?? '—'}`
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
      const badgeState = health.stale && health.status !== 'unavailable' ? 'stale' : health.status;
      setBadge($('health-state'), badgeState);

      const cpuTemp = metrics.cpu_temperature;
      setText('device-cpu-temp', cpuTemp?.available && Number.isFinite(cpuTemp.celsius)
        ? `${cpuTemp.celsius.toFixed(1)} ${cpuTemp.unit}` : 'Unavailable');
      const load = metrics.cpu_load;
      const utilisation = load?.available && Number.isFinite(load.cpu_percent)
        ? `${load.cpu_percent.toFixed(1)}%` : 'Unavailable';
      const averages = [load?.load_1m, load?.load_5m, load?.load_15m];
      setText('device-cpu-load', averages.every(Number.isFinite)
        ? `${utilisation} (load ${averages.join(' / ')})` : utilisation);

      for (const [id, metric, used, total] of [
        ['device-memory', metrics.memory, 'used_mb', 'total_mb'],
        ['device-disk', metrics.disk, 'used_gb', 'total_gb'],
      ]) {
        setText(id, metric?.available && [metric[used], metric[total], metric.used_percent].every(Number.isFinite)
          ? `${metric[used]} / ${metric[total]} ${metric.unit} (${metric.used_percent}%)` : 'Unavailable');
      }
      setText('device-uptime', metrics.uptime?.available && metrics.uptime.uptime_formatted || 'Unavailable');

      const collector = services.collector;
      if (collector) {
        const ageSuffix = typeof collector.age_seconds === 'number' ? ` (${formatAge(collector.age_seconds)})` : '';
        setText('service-collector', `${formatState(collector.status)} · acquisition ${formatState(collector.acquisition_status)}${ageSuffix}`);
      } else {
        setText('service-collector', 'Unavailable');
      }

      const apiSvc = services.api;
      setText('service-api', apiSvc ? formatState(apiSvc.status) : 'Unavailable');

      const mqttSvc = services.mqtt;
      if (!mqttSvc) {
        setText('service-mqtt', 'Unavailable');
      } else if (mqttSvc.enabled === false) {
        setText('service-mqtt', 'DISABLED');
      } else {
        setText('service-mqtt', `${formatState(mqttSvc.status)} · publisher ${formatState(mqttSvc.publisher_status)}`);
      }

      const staleTag = health.stale ? ' · STALE' : '';
      setText('health-metrics', `${formatTime(health.collected_at)}${staleTag}`);
    }

    setText('service-sqlite', formatState(services.sqlite?.status));
    const latestSample = state.measurements;
    setText('node-id', latestSample?.node_id || services.collector?.node_id || 'Unavailable');
    setText('latest-acquisition', latestSample?.timestamp ? formatTime(latestSample.timestamp) : 'No persisted sample');
    setText('api-refresh', state.lastSuccessAt ? formatTime(state.lastSuccessAt) : 'Waiting…');
  }

  function readingQuality(reading) {
    if (!reading || reading.quality === 'missing') return {key: 'missing', label: 'Missing'};
    if (reading.quality === 'stale') return {key: 'stale', label: 'Stale'};
    if (reading.valid !== true || reading.quality !== 'fresh') return {key: 'invalid', label: 'Invalid'};
    if (reading.stale_now) return {key: 'stale', label: 'Stale'};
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
    const measured = document.createElement('p');
    measured.className = 'sensor-meta';
    measured.textContent = reading?.measured_at
      ? `${formatTime(reading.measured_at)} · ${formatAge(reading.age_s)}`
      : 'No observation timestamp';
    card.append(measured);
    if (reading?.error) {
      const error = document.createElement('p');
      error.className = 'sensor-error';
      error.textContent = reading.error;
      card.append(error);
    }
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
    setText('readings-timestamp', `Sample ${sample.sample_id} · ${formatTime(sample.timestamp)}`);
    grid.replaceChildren();
    const sensors = sample.sensors || {};
    for (const name of Object.keys(sensorMeta)) {
      grid.append(renderSensorCard(name, sensors[name]));
    }
  }

  function historyIssues(cycles) {
    const issues = [];
    for (const cycle of cycles) {
      const sample = cycle?.sample || {};
      for (const name of new Set([...Object.keys(sensorMeta), ...Object.keys(sample.sensors || {})])) {
        const reading = sample.sensors?.[name];
        if (!reading || reading.valid !== true || reading.quality !== 'fresh') {
          issues.push({
            timestamp: sample.timestamp,
            sensor: sensorMeta[name]?.label || name,
            quality: reading?.quality || 'missing',
            error: reading?.error || 'No valid reading was stored',
          });
        }
      }
    }
    return issues;
  }

  function renderHistoryQuality(cycles) {
    const summary = $('history-quality');
    const list = $('history-issues');
    const issues = historyIssues(cycles);
    if (summary) {
      const detail = summary.querySelector('p');
      if (detail) {
        detail.textContent = cycles.length
          ? `${issues.length} missing, invalid or stale sensor readings across ${cycles.length} cycles.`
          : 'No persisted cycles are available.';
      }
    }
    if (!list) return;
    list.replaceChildren();
    const visible = issues.slice(0, 20);
    for (const issue of visible) {
      const item = document.createElement('li');
      item.textContent = `${formatTime(issue.timestamp)} · ${issue.sensor}: ${issue.quality} — ${issue.error}`;
      list.append(item);
    }
    if (issues.length > visible.length) {
      const item = document.createElement('li');
      item.textContent = `${issues.length - visible.length} more quality issues are present in the 100-cycle window.`;
      list.append(item);
    }
    list.hidden = !issues.length;
  }

  function drawChart(cycles) {
    const canvas = $('history-chart');
    if (!canvas || !cycles.length) return;
    const context = canvas.getContext('2d');
    if (!context) return;
    const bounds = canvas.getBoundingClientRect();
    const width = Math.max(320, Math.round(bounds.width || 700));
    const height = 250;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);

    const plot = {left: 42, right: width - 14, top: 14, bottom: height - 34};
    const ordered = cycles.slice().reverse();
    const times = ordered.map(cycle => Date.parse(cycle.sample.timestamp));
    const duration = times[times.length - 1] - times[0];
    const xAt = index => duration > 0
      ? plot.left + (times[index] - times[0]) / duration * (plot.right - plot.left)
      : (plot.left + plot.right) / 2;
    const yAt = (value) => plot.bottom - value / 4095 * (plot.bottom - plot.top);

    context.font = '12px system-ui';
    context.lineWidth = 1;
    context.textAlign = 'right';
    context.fillStyle = '#5d7468';
    context.strokeStyle = '#d7e4dc';
    for (const value of [0, 2048, 4095]) {
      const y = yAt(value);
      context.beginPath();
      context.moveTo(plot.left, y);
      context.lineTo(plot.right, y);
      context.stroke();
      context.fillText(String(value), plot.left - 7, y + 4);
    }

    const series = [
      {name: 'moisture', color: '#17644a'},
      {name: 'water', color: '#287a9d'},
    ];
    for (const item of series) {
      context.strokeStyle = item.color;
      context.fillStyle = item.color;
      context.lineWidth = 2;
      context.beginPath();
      let drawing = false;
      for (let index = 0; index < ordered.length; index += 1) {
        const reading = ordered[index]?.sample?.sensors?.[item.name];
        const value = reading?.values?.raw;
        const valid = reading?.valid === true && reading?.quality === 'fresh'
          && reading.units?.raw === 'count' && Number.isFinite(value);
        if (!valid) {
          drawing = false;
          continue;
        }
        const x = xAt(index);
        const y = yAt(value);
        context.fillRect(x - 1.5, y - 1.5, 3, 3);
        if (drawing) context.lineTo(x, y); else context.moveTo(x, y);
        drawing = true;
      }
      context.stroke();
    }

    context.fillStyle = '#a4382e';
    context.font = 'bold 15px system-ui';
    context.textAlign = 'center';
    ordered.forEach((cycle, index) => {
      const sensors = cycle?.sample?.sensors || {};
      const hasBadReading = Object.keys(sensorMeta).some(name => (
        sensors[name]?.valid !== true || sensors[name]?.quality !== 'fresh'
      ));
      if (hasBadReading) context.fillText('×', xAt(index), plot.bottom + 18);
    });
    context.fillStyle = '#5d7468';
    context.font = '12px system-ui';
    context.textAlign = 'left';
    context.fillText(formatTime(ordered[0]?.sample?.timestamp), plot.left, height - 8);
    context.textAlign = 'right';
    context.fillText(formatTime(ordered[ordered.length - 1]?.sample?.timestamp), plot.right, height - 8);
  }

  function renderHistory() {
    const cycles = Array.isArray(state.history?.cycles)
      ? state.history.cycles.slice(0, MAX_CYCLES)
      : [];
    const canvas = $('history-chart');
    const empty = $('history-empty');
    setText('history-count', `${cycles.length} / ${MAX_CYCLES} cycles`);
    if (canvas) canvas.hidden = !cycles.length;
    if (empty) {
      empty.hidden = Boolean(cycles.length);
      empty.textContent = state.history
        ? 'No persisted acquisition history is available.'
        : 'Waiting for a successful history response…';
    }
    renderHistoryQuality(cycles);
    drawChart(cycles);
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
    const header = table.createTHead().insertRow();
    for (const label of ['Measurement', 'Mean', 'Median', 'Unit', 'Valid samples']) {
      const cell = document.createElement('th');
      cell.textContent = label;
      header.append(cell);
    }
    const tbody = table.createTBody();

    for (const item of items) {
      const row = document.createElement('tr');
      const countText = `${item.valid_count} / ${item.total_cycles}`;
      for (const value of [item.label, item.available ? formatValue(item.mean) : 'No valid data',
        item.available ? formatValue(item.median) : '—', item.unit || '—', countText]) {
        const cell = document.createElement('td');
        cell.textContent = value;
        row.append(cell);
      }
      tbody.append(row);
    }

    container.replaceChildren(table);
  }

  function renderEnvironment(result) {
    const data = result.status === 'fulfilled' ? result.value : null;
    const messages = [];
    if (!data) messages.push('Ambient conditions unavailable.');
    else {
      if (data.weather_status !== 'not_needed') {
        messages.push(`Local DHT11 data incomplete or expired (${data.local_error || data.local_quality}).`);
        if (Object.values(data.measurements || {}).some(field => field.fallback)) {
          messages.push('Warning: estimated weather replaces missing local data.');
        } else {
          messages.push(`Weather fallback: ${formatState(data.weather_status)}.`);
        }
      } else messages.push('Local sensor readings are fresh.');
    }
    setText('environment-status', messages.join(' '));
    for (const [field, label, id] of [
      ['temperature_c', 'Temperature', 'environment-temperature'],
      ['humidity_pct', 'Humidity', 'environment-humidity'],
    ]) {
      const reading = data?.measurements?.[field];
      const detail = reading?.fresh
        ? `${formatValue(reading.value)} ${reading.unit} · ${reading.fallback ? 'Open-Meteo estimate' : 'Local DHT11'} · ${formatTime(reading.observed_at)}`
        : 'Unavailable';
      setText(id, `${label}: ${detail}`);
    }
  }

  async function refresh() {
    if (refreshInFlight) return;
    refreshInFlight = true;
    try {
      const [statusRes, measurementsRes, historyRes, healthRes, analyticsRes, envRes] = await Promise.allSettled([
        getJson('/status'),
        getJson('/measurements'),
        getJson('/history?limit=100'),
        getJson('/system/health'),
        getJson(`/analytics?limit=${MAX_CYCLES}`),
        getJson('/environment'),
      ]);

      state.status = statusRes.status === 'fulfilled' ? statusRes.value : null;
      state.measurements = measurementsRes.status === 'fulfilled' ? measurementsRes.value : null;
      state.history = historyRes.status === 'fulfilled' ? historyRes.value : null;
      state.health = healthRes.status === 'fulfilled' ? healthRes.value : null;
      state.analytics = analyticsRes.status === 'fulfilled' ? analyticsRes.value : null;

      const results = [statusRes, measurementsRes, historyRes, healthRes, analyticsRes, envRes];
      const failures = results.filter(r => r.status === 'rejected' && !isNoSamples(r.reason));
      const responded = results.some(r => r.status === 'fulfilled' || r.reason?.status);
      state.noSamples = statusRes.status === 'rejected' && isNoSamples(statusRes.reason);
      if (results.some(r => r.status === 'fulfilled')) {
        state.lastSuccessAt = new Date().toISOString();
        setText('last-refresh', formatTime(state.lastSuccessAt));
      }
      if (!failures.length) {
        setConnection('online', 'API ONLINE');
        showMessage(state.noSamples ? 'Station API is online. Waiting for the first persisted cycle.' : '');
      } else {
        setConnection(responded ? 'degraded' : 'offline', responded ? 'API DEGRADED' : 'API OFFLINE');
        showMessage(failures[0].reason.message, responded ? 'warning' : 'error');
      }

      applyMode();
      renderClassification();
      renderHealth();
      renderMeasurements();
      renderHistory();
      renderAnalytics();
      renderEnvironment(envRes);
    } finally {
      refreshInFlight = false;
    }
  }

  window.addEventListener('resize', () => drawChart(state.history?.cycles || []));

  document.addEventListener('DOMContentLoaded', () => {
    refresh();
    window.setInterval(refresh, POLL_INTERVAL_MS);
  });
})();
