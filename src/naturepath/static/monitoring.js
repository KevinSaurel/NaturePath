(() => {
  'use strict';

  const API_BASE = '/api/v1';
  const MAX_CYCLES = 100;
  const POLL_INTERVAL_MS = 5000;
  const state = {
    status: null,
    measurements: null,
    history: null,
    noSamples: false,
    connection: 'loading',
    lastSuccessAt: null,
  };
  let refreshInFlight = false;

  const sensorMeta = {
    moisture: {label: 'Soil moisture', fields: ['raw', 'millivolts']},
    water: {label: 'Water', fields: ['raw', 'millivolts']},
    environment: {label: 'Ambient environment', fields: ['temperature_c', 'humidity_pct']},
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

  function failureMessage(errors) {
    const first = errors.find((item) => item?.reason instanceof Error);
    if (!first) return 'The station API did not return a response.';
    return first.reason.message;
  }

  function applyMode() {
    setMode(state.status?.mode || state.measurements?.mode || state.history?.mode);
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
    const title = document.createElement('h3');
    title.textContent = meta.label;
    card.append(title);

    const values = document.createElement('div');
    values.className = 'sensor-values';
    const sourceValues = reading?.values || {};
    const units = reading?.units || {};
    for (const field of meta.fields) {
      const row = document.createElement('div');
      row.className = 'sensor-value';
      const value = document.createElement('strong');
      value.textContent = formatValue(sourceValues[field]);
      const unit = document.createElement('span');
      unit.textContent = units[field] || field.replaceAll('_', ' ');
      row.append(value, unit);
      values.append(row);
    }
    card.append(values);

    const quality = readingQuality(reading);
    const qualityBadge = document.createElement('span');
    qualityBadge.className = `sensor-quality ${quality.key}`;
    qualityBadge.textContent = quality.label;
    card.append(qualityBadge);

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
    const measurements = state.measurements;
    if (!grid) return;
    if (!measurements) {
      grid.replaceChildren();
      const empty = document.createElement('p');
      empty.className = 'empty-state';
      empty.textContent = state.noSamples
        ? 'No persisted sample is available yet.'
        : 'Waiting for a successful measurements response…';
      grid.append(empty);
      setText('readings-timestamp', 'No persisted sample');
      return;
    }
    grid.replaceChildren();
    for (const name of Object.keys(sensorMeta)) {
      grid.append(renderSensorCard(name, measurements.sensors?.[name]));
    }
    setText('readings-timestamp', `Sample ${measurements.sample_id || 'unknown'} · ${formatTime(measurements.timestamp)}`);
  }

  function renderHealth() {
    const hasMeasurements = Boolean(state.measurements);
    const healthBadge = $('health-state');
    const healthClass = state.connection === 'online' && hasMeasurements
      ? 'good'
      : state.connection === 'degraded' ? 'caution' : 'unavailable';
    const healthLabel = state.connection === 'online' && hasMeasurements
      ? 'ONLINE'
      : state.connection === 'degraded' ? 'DEGRADED' : 'UNAVAILABLE';
    setBadge(healthBadge, healthClass, healthLabel);
    setText('node-id', state.measurements?.node_id || 'Unavailable');
    setText('latest-acquisition', formatTime(state.measurements?.timestamp));
    setText('api-refresh', state.lastSuccessAt ? formatTime(new Date(state.lastSuccessAt).toISOString()) : 'Waiting…');
    setText('health-metrics', 'Unavailable from the v1 API');
  }

  function historyIssues(cycles) {
    const issues = [];
    for (const cycle of cycles) {
      const sample = cycle?.sample || {};
      for (const [name, reading] of Object.entries(sample.sensors || {})) {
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
    const xAt = (index) => ordered.length === 1
      ? (plot.left + plot.right) / 2
      : plot.left + index / (ordered.length - 1) * (plot.right - plot.left);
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
      context.lineWidth = 2;
      context.beginPath();
      let drawing = false;
      for (let index = 0; index < ordered.length; index += 1) {
        const reading = ordered[index]?.sample?.sensors?.[item.name];
        const value = reading?.values?.raw;
        const valid = reading?.valid === true && reading?.quality === 'fresh'
          && typeof value === 'number' && Number.isFinite(value);
        if (!valid) {
          drawing = false;
          continue;
        }
        const x = xAt(index);
        const y = yAt(value);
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
      const hasBadReading = Object.values(sensors).some((reading) => (
        !reading || reading.valid !== true || reading.quality !== 'fresh'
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

  function renderAll() {
    applyMode();
    renderClassification();
    renderMeasurements();
    renderHealth();
    renderHistory();
  }

  function renderEnvironment(result) {
    const data = result.status === 'fulfilled' ? result.value : null;
    const messages = [];
    if (!data) messages.push('Ambient conditions unavailable.');
    else {
      if (data.weather_status !== 'not_needed') {
        messages.push(`Local DHT11 data incomplete or expired (${data.local_error || data.local_quality}).`);
        if (Object.values(data.measurements).some(field => field.fallback)) {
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
      const reading = data?.measurements[field];
      const detail = reading?.fresh
        ? `${formatValue(reading.value)} ${reading.unit} · ${reading.fallback ? 'Open-Meteo estimate' : 'Local sensor'} · ${formatTime(reading.observed_at)}`
        : 'Unavailable';
      setText(id, `${label}: ${detail}`);
    }
  }

  async function refresh() {
    if (refreshInFlight) return;
    refreshInFlight = true;
    const results = await Promise.allSettled([
      getJson('/status'),
      getJson('/measurements'),
      getJson('/history?limit=100'),
      getJson('/environment'),
    ]);
    refreshInFlight = false;

    const errors = results.filter((result) => result.status === 'rejected');
    const operationalErrors = errors.filter((result) => !isNoSamples(result.reason));
    const successes = results.filter((result) => result.status === 'fulfilled');
    const [statusResult, measurementsResult, historyResult, environmentResult] = results;
    renderEnvironment(environmentResult);
    state.noSamples = false;

    if (statusResult.status === 'fulfilled') state.status = statusResult.value;
    else if (isNoSamples(statusResult.reason)) {
      state.status = null;
      state.noSamples = true;
    }
    if (measurementsResult.status === 'fulfilled') state.measurements = measurementsResult.value;
    else if (isNoSamples(measurementsResult.reason)) {
      state.measurements = null;
      state.noSamples = true;
    }
    if (historyResult.status === 'fulfilled') state.history = historyResult.value;

    if (successes.length) state.lastSuccessAt = Date.now();
    if (!operationalErrors.length) {
      setConnection('online', 'API ONLINE');
      showMessage(state.noSamples ? 'The station API is online, but no acquisition sample has been persisted yet.' : '');
    } else if (successes.length) {
      setConnection('degraded', 'API DEGRADED');
      showMessage(`${failureMessage(operationalErrors)} Showing the last successful data where available.`, 'warning');
    } else {
      setConnection('offline', 'API OFFLINE');
      showMessage(`${failureMessage(operationalErrors)} No new data was received.`, 'error');
    }
    setText('last-refresh', state.lastSuccessAt ? `Last response ${formatTime(new Date(state.lastSuccessAt).toISOString())}` : 'No successful response');
    renderAll();
  }

  window.addEventListener('resize', () => {
    const cycles = Array.isArray(state.history?.cycles) ? state.history.cycles.slice(0, MAX_CYCLES) : [];
    drawChart(cycles);
  });

  renderAll();
  refresh();
  window.setInterval(refresh, POLL_INTERVAL_MS);
})();
