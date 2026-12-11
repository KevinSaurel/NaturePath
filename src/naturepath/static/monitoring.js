(() => {
  'use strict';

  const API_BASE = '/api/v1';
  const MAX_CYCLES = 100;
  const POLL_INTERVAL_MS = 5000;
  const CONDITION_COLORS = {
    good: '#16a34a',
    caution: '#eab308',
    poor: '#dc2626',
    unknown: '#9ca3af',
    unavailable: '#9ca3af',
  };

  const state = {
    activeView: 'trail',
    activeMetric: 'ltci',
    selectedPointId: null,
    forceOfflineMap: false,
    tilesFailed: false,
    status: null,
    measurements: null,
    history: null,
    health: null,
    analytics: null,
    environment: null,
    trailPoints: null,
    trailSummary: null,
    noSamples: false,
    connection: 'loading',
    lastSuccessAt: null,
    actionPending: false,
  };

  let refreshInFlight = false;
  let activeRefreshPromise = null;
  let expiryTimer;
  let leafletMap = null;
  let leafletLayerGroup = null;
  let leafletInitialized = false;

  const sensorMeta = {
    moisture: {label: 'Soil moisture', fields: ['raw', 'millivolts']},
    water: {label: 'Water', fields: ['raw', 'millivolts']},
    environment: {label: 'Ambient environment (DHT11)', fields: ['temperature_c', 'humidity_pct']},
    accelerometer: {label: 'Accelerometer', fields: ['tilt_deg', 'x_g', 'y_g', 'z_g']},
    button: {label: 'Visitor button', fields: ['pressed']},
  };

  const chartSpecs = {
    ltci: {
      label: 'LTCI',
      unit: 'score (0–4)',
      type: 'step',
      color: '#1d643d',
      min: 0,
      max: 4,
      ticks: [0, 1, 2, 3, 4],
    },
    moisture: {
      label: 'Soil moisture',
      unit: 'raw ADC',
      type: 'line',
      color: '#17644a',
      min: 0,
      max: 4095,
      ticks: [0, 2048, 4095],
    },
    water: {
      label: 'Surface water',
      unit: 'detected (0/1)',
      type: 'step',
      color: '#1d5fa7',
      min: 0,
      max: 1,
      ticks: [0, 1],
    },
    inclination: {
      label: 'Inclination',
      unit: 'deg (°)',
      type: 'line',
      color: '#b45309',
      min: 0,
      max: null,
    },
    temperature: {
      label: 'Temperature',
      unit: '°C',
      type: 'line',
      color: '#c2410c',
      min: null,
      max: null,
    },
    humidity: {
      label: 'Relative humidity',
      unit: '%RH',
      type: 'line',
      color: '#0369a1',
      min: 0,
      max: 100,
      ticks: [0, 50, 100],
    },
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

  function setWidth(id, percent) {
    const element = $(id);
    if (!element || !element.style) return;
    const clamped = typeof percent === 'number' && Number.isFinite(percent)
      ? Math.max(0, Math.min(100, percent))
      : 0;
    element.style.width = `${clamped}%`;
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

  function formatConditionWord(value) {
    if (!value) return 'Unavailable';
    const normalized = String(value).replaceAll('_', ' ').toLowerCase();
    return normalized.charAt(0).toUpperCase() + normalized.slice(1);
  }

  function safeClass(value) {
    return String(value || 'unavailable').replace(/[^a-z0-9_-]/gi, '-').toLowerCase();
  }

  function setBadge(element, value, label = formatState(value)) {
    if (!element) return;
    element.className = `state-badge ${safeClass(value)}`;
    element.textContent = label;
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

  function showTrailActionMessage(message, isError = false) {
    const element = $('trail-action-message');
    if (!element) return;
    element.hidden = !message;
    element.className = isError ? 'action-message error' : 'action-message';
    element.textContent = message || '';
  }

  async function requestJson(path, options = {}) {
    let response;
    try {
      response = await fetch(`${API_BASE}${path}`, {
        cache: 'no-store',
        ...options,
        headers: {Accept: 'application/json', ...(options.headers || {})},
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

  function getJson(path) {
    return requestJson(path);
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
      || state.trailSummary?.mode
    );
  }

  function setActiveView(view) {
    const validView = view === 'monitoring' || view === 'health' ? view : 'trail';
    state.activeView = validView;
    for (const key of ['trail', 'monitoring', 'health']) {
      const panel = $(`view-${key}`);
      const tab = $(`tab-${key}`);
      const active = key === validView;
      if (panel) panel.hidden = !active;
      if (tab) {
        tab.className = active ? 'nav-tab active' : 'nav-tab';
        tab.setAttribute?.('aria-selected', active ? 'true' : 'false');
      }
    }
    if (validView === 'trail' && leafletMap && !state.forceOfflineMap && !state.tilesFailed) {
      window.setTimeout(() => leafletMap.invalidateSize?.(), 10);
    }
    if (validView === 'monitoring') {
      drawChart(state.history?.cycles || []);
    }
  }

  function setActiveMetric(metric) {
    if (!chartSpecs[metric]) return;
    state.activeMetric = metric;
    const selector = $('analytics-selector');
    if (selector && Array.isArray(selector.children)) {
      for (const btn of selector.children) {
        const key = btn.dataset?.metric;
        const active = key === metric;
        btn.className = active ? 'var-tab active' : 'var-tab';
        btn.setAttribute?.('aria-selected', active ? 'true' : 'false');
      }
    } else if (typeof document.querySelectorAll === 'function') {
      document.querySelectorAll('.var-tab').forEach((btn) => {
        const active = btn.dataset?.metric === metric;
        btn.className = active ? 'var-tab active' : 'var-tab';
        btn.setAttribute?.('aria-selected', active ? 'true' : 'false');
      });
    }
    drawChart(state.history?.cycles || []);
    renderAnalyticsSummary();
  }

  function liveClassificationState() {
    const status = state.status;
    const classification = status?.current || status?.last_known;
    const deadline = Date.parse(classification?.valid_until);
    const remaining = deadline - Date.now();
    const expired = Boolean(status?.stale || (Number.isFinite(deadline) && remaining <= 0) || !status?.current);
    return {status, classification, expired, remaining};
  }

  function livePreviewSnapshot() {
    const {status, classification, expired} = liveClassificationState();
    const current = expired ? null : status?.current;
    const measurements = state.measurements;
    const environment = state.environment;
    const sameSample = Boolean(
      current?.sample_id && measurements?.sample_id && current.sample_id === measurements.sample_id,
    );
    const envMatches = Boolean(
      environment?.sample_id && current?.sample_id && environment.sample_id === current.sample_id,
    );
    const eligible = Boolean(
      current
      && current.state !== 'unavailable'
      && typeof current.score === 'number'
      && sameSample,
    );
    return {current, classification, expired, measurements, environment, sameSample, envMatches, eligible};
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
    window.clearTimeout(expiryTimer);
    const {status, classification, expired, remaining} = liveClassificationState();
    if (!expired && Number.isFinite(remaining)) {
      expiryTimer = window.setTimeout(() => {
        renderClassification();
        renderTrailPointPanel();
      }, remaining + 1);
    }
    const current = expired ? null : status?.current;
    setBadge($('classification-state'), current?.state || 'unavailable');
    setBadge($('live-factor-badge'), current?.state || 'unavailable');
    setText('classification-score', current?.score !== null && current?.score !== undefined ? `${current.score}/4` : '—');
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
    setText(
      'monitoring-freshness',
      current ? 'Fresh' : expired && classification ? 'Expired / Stale' : 'Unavailable',
    );

    const factors = current?.factors || {};
    const moistureRaw = state.measurements?.sensors?.moisture?.values?.raw;
    const moistureText = factors.soil_moisture
      ? `${formatConditionWord(factors.soil_moisture.condition)}${Number.isFinite(moistureRaw) ? ` (${moistureRaw} ADC)` : ''}`
      : 'Unavailable';
    setText('factor-moisture', moistureText);
    setText('factor-water', factors.surface_water ? formatConditionWord(factors.surface_water.condition) : 'Unavailable');
    setText(
      'factor-inclination',
      factors.inclination && Number.isFinite(factors.inclination.calibrated_tilt_deg)
        ? `${factors.inclination.calibrated_tilt_deg.toFixed(1)} ° · ${formatConditionWord(factors.inclination.condition)}`
        : 'Unavailable',
    );
    renderReasons(classification);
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
    const {current} = liveClassificationState();
    const factors = current?.factors || {};
    if (name === 'moisture' && factors.soil_moisture?.condition) {
      const condRow = document.createElement('div');
      condRow.className = 'sensor-row';
      const condLabel = document.createElement('span');
      condLabel.textContent = 'Condition';
      const condVal = document.createElement('strong');
      condVal.textContent = formatConditionWord(factors.soil_moisture.condition);
      condRow.append(condLabel, condVal);
      values.append(condRow);
    }
    if (name === 'water' && factors.surface_water?.condition) {
      const condRow = document.createElement('div');
      condRow.className = 'sensor-row';
      const condLabel = document.createElement('span');
      condLabel.textContent = 'Surface water';
      const condVal = document.createElement('strong');
      condVal.textContent = formatConditionWord(factors.surface_water.condition);
      condRow.append(condLabel, condVal);
      values.append(condRow);
    }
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

  function renderEnvironment(result) {
    const data = result?.status === 'fulfilled' ? result.value : state.environment;
    const messages = [];
    if (!data) {
      messages.push('Ambient conditions unavailable.');
      setText('monitoring-env-source', 'Unavailable');
      setText('monitoring-env-note', 'No environmental observation available.');
    } else {
      const anyFallback = Object.values(data.measurements || {}).some(field => field.fallback);
      if (data.weather_status !== 'not_needed') {
        messages.push(`Local DHT11 data incomplete or expired (${data.local_error || data.local_quality}).`);
        if (anyFallback) {
          messages.push('Warning: estimated weather replaces missing local data.');
          setText('monitoring-env-source', 'Open-Meteo estimate');
          setText('monitoring-env-note', 'Fallback active; local DHT11 incomplete or expired.');
        } else {
          messages.push(`Weather fallback: ${formatState(data.weather_status)}.`);
          setText('monitoring-env-source', 'Unavailable');
          setText('monitoring-env-note', `Local DHT11 ${data.local_quality || 'unavailable'} · fallback ${data.weather_status}`);
        }
      } else {
        messages.push('Local sensor readings are fresh.');
        setText('monitoring-env-source', 'Local DHT11');
        setText('monitoring-env-note', 'Fresh local sensor readings.');
      }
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

    // System health Environment source card
    if (!data) {
      setText('health-env-primary', 'Unavailable');
      setText('health-env-fallback', 'Open-Meteo fallback: unavailable');
      setText('health-env-updated', 'Last environmental update: —');
    } else {
      const tempReading = data.measurements?.temperature_c;
      const humReading = data.measurements?.humidity_pct;
      const usesFallback = Boolean(tempReading?.fallback || humReading?.fallback);
      const localFresh = data.local_quality === 'fresh' && !usesFallback;
      setText(
        'health-env-primary',
        localFresh ? 'Local DHT11 (operational)' : usesFallback ? 'Open-Meteo fallback active' : `Local DHT11 (${data.local_quality || 'unavailable'})`,
      );
      setText(
        'health-env-fallback',
        `Open-Meteo fallback: ${formatState(data.weather_status)}`,
      );
      const latestObs = tempReading?.observed_at || humReading?.observed_at;
      setText('health-env-updated', `Last environmental update: ${formatTime(latestObs)}`);
    }
  }

  function extractSeriesPoint(cycle, metric) {
    const sample = cycle?.sample || {};
    const sensors = sample.sensors || {};
    const cls = cycle?.classification || {};
    if (metric === 'ltci') {
      const score = cls.score;
      return Number.isInteger(score) && cls.state !== 'unavailable' ? score : null;
    }
    if (metric === 'moisture') {
      const reading = sensors.moisture;
      const value = reading?.values?.raw;
      return reading?.valid === true && reading?.quality === 'fresh'
        && reading.units?.raw === 'count' && Number.isFinite(value)
        ? value
        : null;
    }
    if (metric === 'water') {
      const reading = sensors.water;
      const condition = cls.factors?.surface_water?.condition;
      if (reading?.valid !== true || reading?.quality !== 'fresh') return null;
      if (condition === 'DETECTED') return 1;
      if (condition === 'NOT_DETECTED') return 0;
      return null;
    }
    if (metric === 'inclination') {
      const reading = sensors.accelerometer;
      const angle = cls.factors?.inclination?.calibrated_tilt_deg;
      return reading?.valid === true && reading?.quality === 'fresh' && Number.isFinite(angle)
        ? angle
        : null;
    }
    if (metric === 'temperature' || metric === 'humidity') {
      const reading = sensors.environment;
      const field = metric === 'temperature' ? 'temperature_c' : 'humidity_pct';
      const unit = metric === 'temperature' ? '°C' : '%RH';
      const maxVal = metric === 'temperature' ? 50 : 100;
      const val = reading?.values?.[field];
      const partialDht = reading?.quality === 'invalid' && (reading?.values?.temperature_c === null || reading?.values?.humidity_pct === null);
      const okQuality = reading?.valid === true && reading?.quality === 'fresh' && !reading?.error;
      if ((!okQuality && !partialDht) || reading?.units?.[field] !== unit) return null;
      return typeof val === 'number' && Number.isFinite(val) && val >= 0 && val <= maxVal ? val : null;
    }
    return null;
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
      const detail = summary.querySelector?.('span') || summary.querySelector?.('p');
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

  function renderChartLegend(spec, thresholds) {
    const legend = $('chart-legend');
    if (!legend) return;
    legend.replaceChildren();
    const seriesSpan = document.createElement('span');
    const line = document.createElement('i');
    line.className = 'legend-line';
    if (line.style) line.style.background = spec.color;
    seriesSpan.append(line, `${spec.label} (${spec.unit})`);
    legend.append(seriesSpan);

    const gapSpan = document.createElement('span');
    const mark = document.createElement('i');
    mark.className = 'legend-mark';
    mark.textContent = '×';
    gapSpan.append(mark, 'Missing, stale or invalid (gap)');
    legend.append(gapSpan);

    if (thresholds.length) {
      const threshSpan = document.createElement('span');
      threshSpan.textContent = `Calibration thresholds: ${thresholds.map(t => t.label).join(' · ')}`;
      legend.append(threshSpan);
    }
  }

  function activeThresholds(ordered, metric) {
    const config = ordered.slice().reverse().find(c => c?.classification?.config)?.classification?.config;
    if (!config) return [];
    if (metric === 'inclination' && Array.isArray(config.inclination_thresholds_deg)) {
      return config.inclination_thresholds_deg.map(v => ({value: v, label: `${v}°`}));
    }
    if (metric === 'moisture' && Array.isArray(config.soil_bands_raw)) {
      const labels = ['Dry max', 'Damp min', 'Damp max', 'Wet min'];
      const edges = [
        config.soil_bands_raw[0]?.[1],
        config.soil_bands_raw[1]?.[0],
        config.soil_bands_raw[1]?.[1],
        config.soil_bands_raw[2]?.[0],
      ].filter(v => typeof v === 'number' && Number.isFinite(v));
      return edges.map((v, i) => ({value: v, label: `${labels[i] || 'Band'} ${v}`}));
    }
    return [];
  }

  function drawChart(cycles) {
    const canvas = $('history-chart');
    if (!canvas) return;
    const spec = chartSpecs[state.activeMetric] || chartSpecs.ltci;
    const ordered = cycles.slice().reverse();
    const thresholds = activeThresholds(ordered, state.activeMetric);
    renderChartLegend(spec, thresholds);
    if (!ordered.length) return;

    const context = canvas.getContext('2d');
    if (!context) return;
    const bounds = canvas.getBoundingClientRect();
    const width = Math.max(320, Math.round(bounds.width || 700));
    const height = 260;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, width, height);

    const plot = {left: 52, right: width - 16, top: 16, bottom: height - 34};
    const values = ordered.map(cycle => extractSeriesPoint(cycle, state.activeMetric));
    const finiteValues = values.filter(v => typeof v === 'number' && Number.isFinite(v));

    let yMin = spec.min;
    let yMax = spec.max;
    if (yMin === null) {
      yMin = finiteValues.length ? Math.floor(Math.min(...finiteValues) - 2) : 0;
    }
    if (yMax === null) {
      const obsMax = finiteValues.length ? Math.max(...finiteValues) : 15;
      const threshMax = thresholds.length ? Math.max(...thresholds.map(t => t.value)) : 0;
      yMax = Math.ceil(Math.max(obsMax, threshMax, yMin + 5) * 1.1);
    }
    if (yMax <= yMin) yMax = yMin + 1;

    const times = ordered.map(cycle => Date.parse(cycle?.sample?.timestamp));
    const duration = times[times.length - 1] - times[0];
    const xAt = (index) => (duration > 0
      ? plot.left + ((times[index] - times[0]) / duration) * (plot.right - plot.left)
      : ordered.length > 1
        ? plot.left + (index / (ordered.length - 1)) * (plot.right - plot.left)
        : (plot.left + plot.right) / 2);
    const yAt = (val) => plot.bottom - ((val - yMin) / (yMax - yMin)) * (plot.bottom - plot.top);

    const ticks = spec.ticks || [yMin, Math.round(((yMin + yMax) / 2) * 10) / 10, yMax];
    context.font = '12px system-ui';
    context.lineWidth = 1;
    context.textAlign = 'right';
    context.fillStyle = '#526458';
    context.strokeStyle = '#d7e2d8';
    for (const tick of ticks) {
      const y = yAt(tick);
      context.beginPath();
      context.moveTo(plot.left, y);
      context.lineTo(plot.right, y);
      context.stroke();
      const label = state.activeMetric === 'water' ? (tick === 1 ? 'Yes' : 'No') : String(tick);
      context.fillText(label, plot.left - 8, y + 4);
    }

    if (thresholds.length && context.setLineDash) {
      context.save?.();
      context.setLineDash([4, 4]);
      context.strokeStyle = '#9ca3af';
      for (const th of thresholds) {
        if (th.value >= yMin && th.value <= yMax) {
          const y = yAt(th.value);
          context.beginPath();
          context.moveTo(plot.left, y);
          context.lineTo(plot.right, y);
          context.stroke();
        }
      }
      context.setLineDash([]);
      context.restore?.();
    }

    context.strokeStyle = spec.color;
    context.fillStyle = spec.color;
    context.lineWidth = 2.2;
    context.beginPath();
    let drawing = false;
    let prevX = null;
    let prevY = null;
    for (let index = 0; index < ordered.length; index += 1) {
      const val = values[index];
      if (val === null) {
        drawing = false;
        prevX = null;
        prevY = null;
        continue;
      }
      const x = xAt(index);
      const y = yAt(val);
      context.fillRect(x - 2, y - 2, 4, 4);
      if (drawing) {
        if (spec.type === 'step' && prevX !== null && prevY !== null) {
          context.lineTo(x, prevY);
        }
        context.lineTo(x, y);
      } else {
        context.moveTo(x, y);
      }
      drawing = true;
      prevX = x;
      prevY = y;
    }
    context.stroke();

    context.fillStyle = '#b91c1c';
    context.font = 'bold 14px system-ui';
    context.textAlign = 'center';
    values.forEach((val, index) => {
      if (val === null) context.fillText('×', xAt(index), plot.bottom + 15);
    });

    context.fillStyle = '#526458';
    context.font = '11px system-ui';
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

  function renderAnalyticsSummary() {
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

    const statusLabel = `${String(analytics.window_status || 'empty').toUpperCase()} · ${analytics.cycle_count}/${analytics.window_size}`;
    setBadge($('analytics-state'), analytics.window_status === 'empty' ? 'unavailable' : 'good', statusLabel);

    const range = analytics.time_range || {};
    setText(
      'analytics-window-range',
      range.start && range.end
        ? `Window (${analytics.mode}): ${formatTime(range.start)} → ${formatTime(range.end)}`
        : `Window (${analytics.mode}): no persisted cycles in window`,
    );

    container.replaceChildren();
    const spec = chartSpecs[state.activeMetric] || chartSpecs.ltci;
    const title = document.createElement('h3');
    title.textContent = `${spec.label} summary`;
    container.append(title);

    if (state.activeMetric === 'ltci') {
      const ltci = analytics.ltci || {};
      const dist = ltci.distribution || {};
      const statBox = document.createElement('div');
      statBox.className = 'stat-metric-box';
      const label = document.createElement('span');
      label.className = 'detail-label';
      label.textContent = 'Distribution by condition (no LTCI mean)';
      const validNote = document.createElement('p');
      validNote.className = 'micro-meta';
      validNote.textContent = `Valid cycles: ${ltci.valid_count ?? 0} / ${analytics.cycle_count ?? 0}`;
      statBox.append(label, validNote);

      const list = document.createElement('ul');
      list.className = 'dist-list';
      for (const [key, name] of [['good', 'Good (0–1)'], ['caution', 'Caution (2)'], ['poor', 'Poor (3–4)'], ['unavailable', 'Unavailable']]) {
        const li = document.createElement('li');
        const k = document.createElement('span');
        k.textContent = name;
        const v = document.createElement('strong');
        v.textContent = String(dist[key] ?? 0);
        li.append(k, v);
        list.append(li);
      }
      container.append(statBox, list);
      return;
    }

    if (state.activeMetric === 'water') {
      const water = analytics.surface_water || {};
      const statBox = document.createElement('div');
      statBox.className = 'stat-metric-box';
      const label = document.createElement('span');
      label.className = 'detail-label';
      label.textContent = 'Valid observations with water detected';
      const val = document.createElement('strong');
      val.textContent = water.detected_percent !== null && water.detected_percent !== undefined
        ? `${formatValue(water.detected_percent)} %`
        : 'No valid data';
      const count = document.createElement('p');
      count.className = 'micro-meta';
      count.textContent = `${water.detected_count ?? 0} detected of ${water.valid_count ?? 0} valid (${analytics.cycle_count ?? 0} cycles)`;
      statBox.append(label, val, count);
      container.append(statBox);
      return;
    }

    const metricKeyMap = {
      moisture: 'soil_moisture_raw',
      inclination: 'calibrated_inclination',
      temperature: 'ambient_temperature',
      humidity: 'ambient_humidity',
    };
    const metricData = analytics.metrics?.[metricKeyMap[state.activeMetric]];
    const statBox = document.createElement('div');
    statBox.className = 'stat-metric-box';
    const label = document.createElement('span');
    label.className = 'detail-label';
    label.textContent = state.activeMetric === 'inclination' ? 'Mean & maximum calibrated tilt' : `Mean ${spec.label.toLowerCase()}`;
    const val = document.createElement('strong');
    if (metricData?.available) {
      val.textContent = state.activeMetric === 'inclination'
        ? `Mean ${formatValue(metricData.mean)} ° · Max ${formatValue(metricData.max)} °`
        : `${formatValue(metricData.mean)} ${metricData.unit || ''}`.trim();
    } else {
      val.textContent = 'No valid data';
    }
    const count = document.createElement('p');
    count.className = 'micro-meta';
    count.textContent = `Valid observations: ${metricData?.valid_count ?? 0} / ${metricData?.total_cycles ?? analytics.cycle_count ?? 0}`;
    statBox.append(label, val, count);
    container.append(statBox);
  }

  function renderHealth() {
    const health = state.health;
    const metrics = health?.metrics || {};
    const services = health?.services || {};

    if (!health) {
      setBadge($('health-state'), 'unavailable');
      setBadge($('health-top-collector'), 'unavailable');
      setBadge($('health-top-api'), 'unavailable');
      setBadge($('health-top-mqtt'), 'unavailable');
      setBadge($('health-top-storage'), 'unavailable');
      setText('device-cpu-temp', 'Unavailable');
      setText('device-cpu-load', 'Unavailable');
      setText('device-memory', 'Unavailable');
      setText('device-disk', 'Unavailable');
      setText('device-uptime', 'Unavailable');
      setWidth('meter-cpu', 0);
      setWidth('meter-memory', 0);
      setWidth('meter-disk', 0);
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
      setWidth('meter-cpu', load?.available ? load.cpu_percent : 0);

      for (const [id, meterId, metric, used, total] of [
        ['device-memory', 'meter-memory', metrics.memory, 'used_mb', 'total_mb'],
        ['device-disk', 'meter-disk', metrics.disk, 'used_gb', 'total_gb'],
      ]) {
        const ok = metric?.available && [metric[used], metric[total], metric.used_percent].every(Number.isFinite);
        setText(id, ok ? `${metric[used]} / ${metric[total]} ${metric.unit} (${metric.used_percent}%)` : 'Unavailable');
        setWidth(meterId, ok ? metric.used_percent : 0);
      }
      setText('device-uptime', metrics.uptime?.available && metrics.uptime.uptime_formatted || 'Unavailable');

      const collector = services.collector;
      if (collector) {
        const ageSuffix = typeof collector.age_seconds === 'number' ? ` (${formatAge(collector.age_seconds)})` : '';
        setText('service-collector', `${formatState(collector.status)} · acquisition ${formatState(collector.acquisition_status)}${ageSuffix}`);
        const colBadge = collector.status === 'running' && collector.acquisition_status === 'operational'
          ? 'running'
          : collector.acquisition_status === 'stale' ? 'stale' : collector.status;
        setBadge($('health-top-collector'), colBadge);
        setText('health-top-collector-sub', `Acquisition ${formatState(collector.acquisition_status)}${ageSuffix}`);
      } else {
        setText('service-collector', 'Unavailable');
        setBadge($('health-top-collector'), 'unavailable');
        setText('health-top-collector-sub', 'Collector status unavailable');
      }

      const apiSvc = services.api;
      setText('service-api', apiSvc ? `${formatState(apiSvc.status)}${apiSvc.pid ? ` · PID ${apiSvc.pid}` : ''}` : 'Unavailable');
      setBadge($('health-top-api'), apiSvc?.status || 'unavailable');
      setText('health-top-api-sub', apiSvc?.pid ? `Process PID ${apiSvc.pid}` : 'API metadata unavailable');

      const mqttSvc = services.mqtt;
      if (!mqttSvc) {
        setText('service-mqtt', 'Unavailable');
        setBadge($('health-top-mqtt'), 'unavailable');
        setText('health-top-mqtt-sub', 'MQTT status unavailable');
      } else if (mqttSvc.enabled === false) {
        setText('service-mqtt', 'DISABLED');
        setBadge($('health-top-mqtt'), 'disabled', 'DISABLED');
        setText('health-top-mqtt-sub', 'Optional broker publishing disabled');
      } else {
        setText('service-mqtt', `${formatState(mqttSvc.status)} · publisher ${formatState(mqttSvc.publisher_status)}`);
        setBadge($('health-top-mqtt'), mqttSvc.status);
        setText('health-top-mqtt-sub', mqttSvc.broker ? `Broker ${mqttSvc.broker}` : 'Broker configured');
      }

      const sqliteSvc = services.sqlite;
      setBadge($('health-top-storage'), sqliteSvc?.status || 'unavailable');
      setText('health-top-storage-sub', sqliteSvc?.last_persisted_at
        ? `Last write ${formatTime(sqliteSvc.last_persisted_at)}`
        : sqliteSvc?.readable ? 'SQLite readable (no cycles yet)' : 'Storage check unavailable');

      const staleTag = health.stale ? ' · STALE' : '';
      setText('health-metrics', `${formatTime(health.collected_at)}${staleTag}`);
    }

    setText('service-sqlite', formatState(services.sqlite?.status));
    const latestSample = state.measurements;
    setText('node-id', latestSample?.node_id || services.collector?.node_id || 'Unavailable');
    setText('latest-acquisition', latestSample?.timestamp ? formatTime(latestSample.timestamp) : 'No persisted sample');
    setText('api-refresh', state.lastSuccessAt ? formatTime(state.lastSuccessAt) : 'Waiting…');

    const notesList = $('health-operational-notes');
    if (notesList) {
      notesList.replaceChildren();
      const notes = [];
      const activeMode = health?.mode || state.status?.mode;
      notes.push(`Active dataset mode: ${activeMode ? activeMode.toUpperCase() : 'UNKNOWN'}.`);
      notes.push(
        state.trailSummary?.recorded_count > 0
          ? `Recorded multipoint demo has ${state.trailSummary.recorded_count} / ${state.trailSummary.total_count} points stored.`
          : 'Recorded multipoint demo currently has 0 / 5 points stored.',
      );
      if (health?.stale) {
        notes.push('Health snapshot is stale; values reflect the last cached probe.');
      } else if (health) {
        notes.push(`Overall backend health status: ${formatState(health.status)}.`);
      } else {
        notes.push('Backend health telemetry is currently unavailable.');
      }
      for (const text of notes) {
        const li = document.createElement('li');
        li.textContent = text;
        notesList.append(li);
      }
    }
  }

  function pointState(point) {
    return point?.capture?.classification?.state || 'unknown';
  }

  function pointColor(stateKey) {
    return CONDITION_COLORS[stateKey] || CONDITION_COLORS.unknown;
  }

  function selectPoint(pointId) {
    state.selectedPointId = pointId;
    renderTrailMapAndSelector();
    renderTrailPointPanel();
  }

  function renderOfflineSchematic(points) {
    const svg = $('trail-schematic');
    if (!svg) return;
    const createSvg = (tag) => (typeof document.createElementNS === 'function'
      ? document.createElementNS('http://www.w3.org/2000/svg', tag)
      : document.createElement(tag));

    svg.replaceChildren();
    const coords = [
      {x: 65, y: 245},
      {x: 155, y: 190},
      {x: 255, y: 145},
      {x: 350, y: 95},
      {x: 445, y: 55},
    ];

    const stream = createSvg('path');
    stream.setAttribute?.('d', 'M 175 20 Q 240 120, 260 155 T 360 290');
    stream.setAttribute?.('fill', 'none');
    stream.setAttribute?.('stroke', '#93c5fd');
    stream.setAttribute?.('stroke-width', '8');
    stream.setAttribute?.('stroke-linecap', 'round');
    svg.append(stream);

    const trailPath = createSvg('path');
    trailPath.setAttribute?.('d', 'M 65 245 C 110 215, 130 205, 155 190 C 195 168, 220 162, 255 145 C 300 122, 320 112, 350 95 C 390 74, 415 68, 445 55');
    trailPath.setAttribute?.('fill', 'none');
    trailPath.setAttribute?.('stroke', '#3b7a57');
    trailPath.setAttribute?.('stroke-width', '5');
    trailPath.setAttribute?.('stroke-linecap', 'round');
    svg.append(trailPath);

    points.forEach((point, index) => {
      const pos = coords[index] || {x: 65 + index * 90, y: 150};
      const st = pointState(point);
      const selected = point.point_id === state.selectedPointId;
      const g = createSvg('g');
      g.setAttribute?.('class', 'schematic-node');
      g.setAttribute?.('role', 'button');
      g.setAttribute?.('tabindex', '0');
      if (g.style) g.style.cursor = 'pointer';
      g.addEventListener?.('click', () => selectPoint(point.point_id));

      if (selected) {
        const ring = createSvg('circle');
        ring.setAttribute?.('cx', String(pos.x));
        ring.setAttribute?.('cy', String(pos.y));
        ring.setAttribute?.('r', '14');
        ring.setAttribute?.('fill', 'rgba(29, 100, 61, 0.18)');
        ring.setAttribute?.('stroke', '#1d643d');
        ring.setAttribute?.('stroke-width', '2');
        g.append(ring);
      }

      const dot = createSvg('circle');
      dot.setAttribute?.('cx', String(pos.x));
      dot.setAttribute?.('cy', String(pos.y));
      dot.setAttribute?.('r', selected ? '9' : '7');
      dot.setAttribute?.('fill', pointColor(st));
      dot.setAttribute?.('stroke', '#ffffff');
      dot.setAttribute?.('stroke-width', '2.5');
      g.append(dot);

      const label = createSvg('text');
      label.setAttribute?.('x', String(pos.x + 12));
      label.setAttribute?.('y', String(pos.y + 4));
      label.setAttribute?.('fill', '#16241a');
      label.setAttribute?.('font-size', '12');
      label.setAttribute?.('font-weight', selected ? '700' : '600');
      label.textContent = `${point.label} (${point.distance_m} m)`;
      g.append(label);
      svg.append(g);
    });
  }

  function renderTrailMapAndSelector() {
    const points = Array.isArray(state.trailPoints) ? state.trailPoints : [];
    if (points.length && !points.some(p => p.point_id === state.selectedPointId)) {
      state.selectedPointId = points[0].point_id;
    }

    // Textual fallback point selector (always interactive)
    const list = $('trail-point-list');
    if (list) {
      list.replaceChildren();
      for (const point of points) {
        const btn = document.createElement('button');
        btn.type = 'button';
        const selected = point.point_id === state.selectedPointId;
        btn.className = selected ? 'point-chip selected' : 'point-chip';
        btn.setAttribute?.('role', 'option');
        btn.setAttribute?.('aria-selected', selected ? 'true' : 'false');
        btn.addEventListener?.('click', () => selectPoint(point.point_id));

        const nameSpan = document.createElement('span');
        nameSpan.textContent = `${point.label} · ${point.distance_m} m`;
        const dot = document.createElement('i');
        const st = pointState(point);
        dot.className = `legend-dot ${st === 'unavailable' ? 'unknown' : st}`;
        btn.append(nameSpan, dot);
        list.append(btn);
      }
    }

    renderOfflineSchematic(points);

    const hasLeaflet = typeof window.L !== 'undefined' && typeof window.L?.map === 'function';
    const useOffline = !hasLeaflet || state.forceOfflineMap || state.tilesFailed;
    const mapHost = $('trail-map');
    const fallbackHost = $('trail-offline-fallback');
    if (mapHost) mapHost.hidden = useOffline;
    if (fallbackHost) fallbackHost.hidden = !useOffline;

    const toggleBtn = $('toggle-map-fallback');
    if (toggleBtn) {
      toggleBtn.hidden = !hasLeaflet;
      toggleBtn.textContent = useOffline ? 'OSM map view' : 'Offline view';
    }

    if (useOffline) {
      setText(
        'map-status-note',
        !hasLeaflet
          ? 'Leaflet unavailable offline; showing schematic & point selector.'
          : state.tilesFailed
            ? 'Map tiles unavailable offline; showing schematic & point selector.'
            : 'Showing offline schematic & point selector.',
      );
      return;
    }

    setText('map-status-note', 'OpenStreetMap trail view · click any node to inspect or record.');

    if (!leafletInitialized && mapHost) {
      try {
        leafletMap = window.L.map('trail-map', {zoomControl: true});
        const tiles = window.L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
          maxZoom: 19,
          attribution: '&copy; OpenStreetMap contributors',
        });
        tiles.on?.('tileerror', () => {
          state.tilesFailed = true;
          renderTrailMapAndSelector();
        });
        tiles.addTo(leafletMap);
        leafletLayerGroup = window.L.layerGroup().addTo(leafletMap);
        leafletInitialized = true;
      } catch (_err) {
        state.tilesFailed = true;
        renderTrailMapAndSelector();
        return;
      }
    }

    if (leafletMap && leafletLayerGroup && points.length) {
      leafletLayerGroup.clearLayers();
      const latLngs = points.map(p => [p.latitude, p.longitude]);
      window.L.polyline(latLngs, {color: '#2f6f4e', weight: 4, opacity: 0.85}).addTo(leafletLayerGroup);
      for (const point of points) {
        const st = pointState(point);
        const selected = point.point_id === state.selectedPointId;
        const marker = window.L.circleMarker([point.latitude, point.longitude], {
          radius: selected ? 10 : 7,
          color: selected ? '#16241a' : '#ffffff',
          weight: selected ? 3 : 2,
          fillColor: pointColor(st),
          fillOpacity: 1,
        });
        marker.bindTooltip?.(`${point.label} (${point.distance_m} m) · ${formatState(st)}`);
        marker.on?.('click', () => selectPoint(point.point_id));
        marker.addTo(leafletLayerGroup);
      }
      leafletMap.fitBounds(latLngs, {padding: [28, 28]});
    }
  }

  function renderTrailSummary() {
    const summary = state.trailSummary;
    const points = Array.isArray(state.trailPoints) ? state.trailPoints : [];
    const labelFor = (pointId) => points.find(p => p.point_id === pointId)?.label || pointId;

    if (!summary) {
      setBadge($('trail-global-state'), 'unavailable');
      setText('trail-global-score', '—');
      setText('trail-global-note', 'Waiting for recorded trail summary…');
      setText('trail-recorded-count', '0 / 5');
      setText('trail-distribution', '0 good · 0 caution · 0 poor · 5 unknown');
      setText('trail-first-point-title', 'First affected point');
      setText('trail-first-point-distance', '—');
      setText('trail-first-point-name', 'Unavailable');
      setText('trail-last-update', '—');
      const resetBtn = $('trail-reset-btn');
      if (resetBtn) resetBtn.disabled = true;
      return;
    }

    setBadge($('trail-global-state'), summary.state);
    if (summary.score !== null && summary.score !== undefined) {
      setText('trail-global-score', `${summary.score} / 4`);
      setText('trail-global-note', 'Complete 5-point recorded trail condition (GTCI).');
    } else if (summary.worst_known_score !== null && summary.worst_known_score !== undefined) {
      setText('trail-global-score', `Worst ${summary.worst_known_score}/4`);
      setText('trail-global-note', 'Partial demo: some trail points are still unknown.');
    } else {
      setText('trail-global-score', '—');
      setText('trail-global-note', 'No recorded trail points yet.');
    }

    setText('trail-recorded-count', `${summary.recorded_count ?? 0} / ${summary.total_count ?? 5}`);
    const dist = summary.distribution || {};
    setText(
      'trail-distribution',
      `${dist.good ?? 0} good · ${dist.caution ?? 0} caution · ${dist.poor ?? 0} poor · ${dist.unknown ?? 0} unknown`,
    );

    if (summary.first_poor) {
      setText('trail-first-point-title', 'First poor point');
      setText('trail-first-point-distance', `${summary.first_poor.distance_m} m`);
      setText('trail-first-point-name', labelFor(summary.first_poor.point_id));
    } else if (summary.first_caution) {
      setText('trail-first-point-title', 'First caution point');
      setText('trail-first-point-distance', `${summary.first_caution.distance_m} m`);
      setText('trail-first-point-name', labelFor(summary.first_caution.point_id));
    } else if (summary.first_unknown) {
      setText('trail-first-point-title', 'First unknown point');
      setText('trail-first-point-distance', `${summary.first_unknown.distance_m} m`);
      setText('trail-first-point-name', labelFor(summary.first_unknown.point_id));
    } else {
      setText('trail-first-point-title', 'Trail coverage');
      setText('trail-first-point-distance', 'All good');
      setText('trail-first-point-name', 'All 5 points recorded as good');
    }

    const captureTimes = points
      .map(p => p.capture?.captured_at || p.capture?.sample?.timestamp)
      .filter(Boolean)
      .sort();
    setText('trail-last-update', captureTimes.length ? formatTime(captureTimes[captureTimes.length - 1]) : 'No captures');
    setText('trail-demo-context', `Context: ${summary.context || 'recorded_demo'} · mode ${summary.mode || 'unknown'}`);

    const resetBtn = $('trail-reset-btn');
    if (resetBtn) {
      resetBtn.disabled = state.actionPending || (summary.recorded_count ?? 0) === 0;
    }
  }

  function renderTrailPointPanel() {
    const points = Array.isArray(state.trailPoints) ? state.trailPoints : [];
    const index = points.findIndex(p => p.point_id === state.selectedPointId);
    const point = index >= 0 ? points[index] : points[0];

    if (!point) {
      setText('selected-point-title', 'No trail points');
      setText('selected-point-meta', 'Waiting for /api/v1/trail/points…');
      setBadge($('selected-point-badge'), 'unavailable', 'UNKNOWN');
      const captureBtn = $('trail-capture-btn');
      if (captureBtn) captureBtn.disabled = true;
      return;
    }

    const ordinal = String(index + 1).padStart(2, '0');
    setText('selected-point-title', `${ordinal} · ${point.label}`);
    const capture = point.capture;
    const recCls = capture?.classification;
    const recSample = capture?.sample;
    const recState = recCls?.state || 'unknown';
    setBadge($('selected-point-badge'), recState === 'unknown' ? 'unavailable' : recState, formatState(recState));
    setText(
      'selected-point-meta',
      `${point.distance_m} m from entrance · ${capture ? `Captured ${formatTime(capture.captured_at || recSample?.timestamp)}` : 'Not recorded yet'}`,
    );

    setText('recorded-capture-time', capture ? formatTime(capture.captured_at || recSample?.timestamp) : 'None');
    if (capture && recCls && recSample) {
      const recFactors = recCls.factors || {};
      const recSensors = recSample.sensors || {};
      const envValues = recSensors.environment?.values || {};
      const envValid = recSensors.environment?.valid === true && recSensors.environment?.quality === 'fresh';
      setText('rec-ltci', `${formatState(recCls.state)} · ${recCls.score}/4`);
      setText(
        'rec-moisture',
        recFactors.soil_moisture
          ? `${formatConditionWord(recFactors.soil_moisture.condition)}${Number.isFinite(recFactors.soil_moisture.raw) ? ` (${recFactors.soil_moisture.raw} ADC)` : ''}`
          : 'Unavailable',
      );
      setText('rec-water', recFactors.surface_water ? formatConditionWord(recFactors.surface_water.condition) : 'Unavailable');
      const recAngle = recFactors.inclination?.calibrated_tilt_deg ?? recSample.calibrated_tilt_deg;
      setText('rec-inclination', Number.isFinite(recAngle) ? `${recAngle.toFixed(1)} °` : 'Unavailable');
      setText(
        'rec-temperature',
        envValid && Number.isFinite(envValues.temperature_c) ? `${formatValue(envValues.temperature_c)} °C (Local)` : 'Unavailable',
      );
      setText(
        'rec-humidity',
        envValid && Number.isFinite(envValues.humidity_pct) ? `${formatValue(envValues.humidity_pct)} %RH (Local)` : 'Unavailable',
      );
    } else {
      for (const id of ['rec-ltci', 'rec-moisture', 'rec-water', 'rec-inclination', 'rec-temperature', 'rec-humidity']) {
        setText(id, '—');
      }
    }

    const preview = livePreviewSnapshot();
    const captureBtn = $('trail-capture-btn');
    if (captureBtn) {
      captureBtn.textContent = capture ? 'Replace capture' : 'Save capture';
      captureBtn.disabled = state.actionPending || !preview.eligible;
    }

    if (preview.eligible) {
      const {current, measurements, environment, envMatches} = preview;
      const factors = current.factors || {};
      setText('live-preview-status', `Fresh · ${current.sample_id.slice(0, 8)}`);
      setText('live-ltci', `${formatState(current.state)} · ${current.score}/4`);
      setText(
        'live-moisture',
        factors.soil_moisture
          ? `${formatConditionWord(factors.soil_moisture.condition)}${Number.isFinite(factors.soil_moisture.raw) ? ` (${factors.soil_moisture.raw} ADC)` : ''}`
          : 'Unavailable',
      );
      setText('live-water', factors.surface_water ? formatConditionWord(factors.surface_water.condition) : 'Unavailable');
      const liveAngle = factors.inclination?.calibrated_tilt_deg ?? measurements.calibrated_tilt_deg;
      setText('live-inclination', Number.isFinite(liveAngle) ? `${liveAngle.toFixed(1)} °` : 'Unavailable');

      const tempField = envMatches ? environment?.measurements?.temperature_c : null;
      const humField = envMatches ? environment?.measurements?.humidity_pct : null;
      const localEnv = measurements.sensors?.environment;
      const localOk = localEnv?.valid === true && localEnv?.quality === 'fresh';

      setText(
        'live-temperature',
        tempField?.fresh
          ? `${formatValue(tempField.value)} ${tempField.unit} (${tempField.fallback ? 'Open-Meteo' : 'Local'})`
          : localOk && Number.isFinite(localEnv.values?.temperature_c)
            ? `${formatValue(localEnv.values.temperature_c)} °C (Local)`
            : 'Unavailable',
      );
      setText(
        'live-humidity',
        humField?.fresh
          ? `${formatValue(humField.value)} ${humField.unit} (${humField.fallback ? 'Open-Meteo' : 'Local'})`
          : localOk && Number.isFinite(localEnv.values?.humidity_pct)
            ? `${formatValue(localEnv.values.humidity_pct)} %RH (Local)`
            : 'Unavailable',
      );
      setText('live-preview-note', `Ready to confirm sample ${current.sample_id} for ${point.label}.`);
    } else {
      const reason = preview.expired && preview.classification
        ? 'Current classification expired; waiting for a fresh sample.'
        : preview.current && !preview.sameSample
          ? 'Synchronizing live classification and measurements to the same sample ID…'
          : 'No fresh valid classification is available to capture.';
      setText(
        'live-preview-status',
        preview.expired && preview.classification
          ? 'Expired'
          : preview.current && !preview.sameSample ? 'Syncing…' : 'Unavailable',
      );
      for (const id of ['live-ltci', 'live-moisture', 'live-water', 'live-inclination', 'live-temperature', 'live-humidity']) {
        setText(id, '—');
      }
      setText('live-preview-note', reason);
    }
  }

  async function confirmCapture() {
    const points = Array.isArray(state.trailPoints) ? state.trailPoints : [];
    const point = points.find(p => p.point_id === state.selectedPointId);
    const preview = livePreviewSnapshot();
    if (!point || !preview.eligible || state.actionPending) return;

    state.actionPending = true;
    renderTrailPointPanel();
    renderTrailSummary();
    showTrailActionMessage(`Saving capture for ${point.label}…`);

    try {
      const summary = await requestJson(`/trail/points/${encodeURIComponent(point.point_id)}/capture`, {
        method: 'PUT',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({sample_id: preview.current.sample_id}),
      });
      state.trailSummary = summary;
      await refresh({force: true});
      showTrailActionMessage(`Saved sample ${preview.current.sample_id.slice(0, 8)} to ${point.label}.`);
    } catch (error) {
      showTrailActionMessage(error.message || 'Capture rejected by station API.', true);
    } finally {
      state.actionPending = false;
      renderTrailPointPanel();
      renderTrailSummary();
    }
  }

  async function executeReset() {
    if (state.actionPending) return;
    state.actionPending = true;
    const confirmBox = $('trail-reset-confirm');
    if (confirmBox) confirmBox.hidden = true;
    renderTrailPointPanel();
    renderTrailSummary();
    showTrailActionMessage('Resetting recorded trail demonstration…');

    try {
      const summary = await requestJson('/trail/reset', {method: 'POST'});
      state.trailSummary = summary;
      await refresh({force: true});
      showTrailActionMessage('Recorded trail captures cleared (0 / 5).');
    } catch (error) {
      showTrailActionMessage(error.message || 'Trail reset failed.', true);
    } finally {
      state.actionPending = false;
      renderTrailPointPanel();
      renderTrailSummary();
    }
  }

  async function refresh(options = {}) {
    if (refreshInFlight) {
      if (!options.force || !activeRefreshPromise) return;
      await activeRefreshPromise;
    }
    refreshInFlight = true;
    const run = async () => {
      try {
        const [
          statusRes, measurementsRes, historyRes, healthRes,
          analyticsRes, envRes, trailPointsRes, trailSummaryRes,
        ] = await Promise.allSettled([
          getJson('/status'),
          getJson('/measurements'),
          getJson('/history?limit=100'),
          getJson('/system/health'),
          getJson(`/analytics?limit=${MAX_CYCLES}`),
          getJson('/environment'),
          getJson('/trail/points'),
          getJson('/trail/summary'),
        ]);

        state.status = statusRes.status === 'fulfilled' ? statusRes.value : null;
        state.measurements = measurementsRes.status === 'fulfilled' ? measurementsRes.value : null;
        state.history = historyRes.status === 'fulfilled' ? historyRes.value : null;
        state.health = healthRes.status === 'fulfilled' ? healthRes.value : null;
        state.analytics = analyticsRes.status === 'fulfilled' ? analyticsRes.value : null;
        state.environment = envRes.status === 'fulfilled' ? envRes.value : null;
        state.trailPoints = trailPointsRes.status === 'fulfilled' ? (trailPointsRes.value?.points ?? null) : null;
        state.trailSummary = trailSummaryRes.status === 'fulfilled' ? trailSummaryRes.value : null;

        const results = [
          statusRes, measurementsRes, historyRes, healthRes,
          analyticsRes, envRes, trailPointsRes, trailSummaryRes,
        ];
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
        renderMeasurements();
        renderEnvironment(envRes);
        renderHistory();
        renderAnalyticsSummary();
        renderHealth();
        renderTrailSummary();
        renderTrailMapAndSelector();
        renderTrailPointPanel();
      } finally {
        refreshInFlight = false;
        activeRefreshPromise = null;
      }
    };
    activeRefreshPromise = run();
    return activeRefreshPromise;
  }

  function wireInteractions() {
    for (const key of ['trail', 'monitoring', 'health']) {
      const tab = $(`tab-${key}`);
      tab?.addEventListener?.('click', () => {
        setActiveView(key);
        if (window.location) {
          try {
            window.history?.replaceState?.(null, '', `#${key}`);
          } catch (_err) {
            // Ignore history restrictions in embedded test contexts.
          }
        }
      });
    }

    const selector = $('analytics-selector');
    if (selector && Array.isArray(selector.children)) {
      for (const btn of selector.children) {
        btn.addEventListener?.('click', () => setActiveMetric(btn.dataset?.metric));
      }
    } else if (typeof document.querySelectorAll === 'function') {
      document.querySelectorAll('.var-tab').forEach((btn) => {
        btn.addEventListener?.('click', () => setActiveMetric(btn.dataset?.metric));
      });
    }

    $('toggle-map-fallback')?.addEventListener?.('click', () => {
      state.forceOfflineMap = !state.forceOfflineMap;
      renderTrailMapAndSelector();
    });
    $('trail-capture-btn')?.addEventListener?.('click', confirmCapture);
    $('trail-reset-btn')?.addEventListener?.('click', () => {
      const box = $('trail-reset-confirm');
      if (box) box.hidden = false;
    });
    $('trail-reset-cancel-btn')?.addEventListener?.('click', () => {
      const box = $('trail-reset-confirm');
      if (box) box.hidden = true;
    });
    $('trail-reset-confirm-btn')?.addEventListener?.('click', executeReset);
  }

  window.addEventListener('resize', () => {
    if (state.activeView === 'monitoring') drawChart(state.history?.cycles || []);
    if (state.activeView === 'trail' && leafletMap) leafletMap.invalidateSize?.();
  });

  document.addEventListener('DOMContentLoaded', () => {
    const hash = window.location?.hash?.replace('#', '');
    if (hash === 'monitoring' || hash === 'health' || hash === 'trail') {
      setActiveView(hash);
    } else {
      setActiveView('trail');
    }
    wireInteractions();
    refresh();
    window.setInterval(refresh, POLL_INTERVAL_MS);
  });
})();
