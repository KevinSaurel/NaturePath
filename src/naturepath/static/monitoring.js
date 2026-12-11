(() => {
  'use strict';

  const POLL_INTERVAL = 5000;
  const UNAVAILABLE = 'Unavailable';
  const DASH = '—';
  const CONDITIONS = ['good', 'caution', 'poor'];
  const COLORS = {good: '#44a820', caution: '#e8b709', poor: '#e62e31', unknown: '#9da6a7'};
  const METRICS = {
    ltci: {key: 'ltci', label: 'LTCI', range: [0, 4], step: true},
    moisture: {key: 'soil_moisture_raw', label: 'Soil moisture', unit: 'ADC', range: [0, 4095], thresholds: 'soil_thresholds_raw'},
    water: {key: 'surface_water', label: 'Surface water', range: [0, 1], step: true},
    inclination: {key: 'calibrated_inclination', label: 'Inclination', unit: '°', thresholds: 'inclination_thresholds_deg'},
    temperature: {key: 'ambient_temperature', label: 'Temperature', unit: '°C'},
    humidity: {key: 'ambient_humidity', label: 'Relative humidity', unit: '%RH', range: [0, 100]},
  };
  const COMPARISON_FIELDS = ['ltci', 'moisture', 'water', 'inclination', 'temperature', 'humidity'];
  const $ = id => document.getElementById(id);
  const setText = (id, value) => { $(id).textContent = value; };
  const title = value => typeof value === 'string' && value
    ? value.toLowerCase().replaceAll('_', ' ').replace(/^./, c => c.toUpperCase()) : UNAVAILABLE;
  const number = (value, unit = '') => Number.isFinite(value)
    ? `${new Intl.NumberFormat('en-GB', {maximumFractionDigits: 2}).format(value)}${unit ? ' ' + unit : ''}`
    : UNAVAILABLE;
  const dateFormat = new Intl.DateTimeFormat('en-US', {month: 'short', day: 'numeric', year: 'numeric'});
  const clockFormat = new Intl.DateTimeFormat('en-GB', {hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  const secondsFormat = new Intl.DateTimeFormat('en-GB', {hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'});
  const time = (value, seconds = false) => {
    const stamp = Number.isFinite(value) ? value : Date.parse(value);
    if (!Number.isFinite(stamp)) return DASH;
    return `${dateFormat.format(stamp)}, ${(seconds ? secondsFormat : clockFormat).format(stamp)}`;
  };
  const axisTime = value => new Date(value).toLocaleTimeString('en-GB');
  const label = point => `Point ${point.ordinal}`;
  const scoreText = (classification, missing = UNAVAILABLE) => (
    CONDITIONS.includes(classification?.state) && Number.isInteger(classification?.score)
      && classification.score >= 0 && classification.score <= 4
      ? `${title(classification.state)} · ${classification.score}/4` : missing
  );
  const setPill = (id, value, tone = 'unknown') => {
    const element = $(id);
    element.classList.add('pill');
    element.dataset.tone = tone;
    element.textContent = value;
  };

  let station, analytics, health, trail;
  let points = [];
  let selectedId;
  let metric = 'ltci';
  let activeView = 'trail';
  let pendingAction = false;
  let refreshPromise;
  let expiryTimer;
  let serverOffset = 0;
  const stationNow = () => Date.now() + serverOffset;

  async function request(path, options) {
    const response = await fetch('/api/v1' + path, {
      cache: 'no-store', signal: AbortSignal.timeout(4500), ...options,
    });
    const data = await response.json();
    if (!response.ok) {
      if (response.status === 404 && data.error?.code === 'no_samples') return null;
      throw new Error(data.error?.message || `Station API returned HTTP ${response.status}.`);
    }
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('Station API returned an invalid response.');
    return data;
  }

  function liveSnapshot(now = stationNow()) {
    const status = station?.classification_status;
    const candidate = status?.current || status?.last_known;
    const sameSample = Boolean(station?.sample_id && candidate?.sample_id === station.sample_id);
    const deadline = Date.parse(candidate?.valid_until);
    const sampleTime = Date.parse(station?.timestamp);
    const interval = candidate?.config?.acquisition_interval_s;
    const expiresAt = Number.isFinite(deadline) ? deadline : sampleTime + 2 * interval * 1000;
    const expired = Boolean(sameSample && (status.stale || (Number.isFinite(expiresAt) && now > expiresAt)));
    const current = sameSample && !expired ? status?.current : null;
    const environment = station?.environment?.sample_id === station?.sample_id ? station?.environment : null;
    const eligible = Boolean(current?.data_quality?.mandatory_valid === true && Number.isFinite(deadline)
      && scoreText(current) !== UNAVAILABLE);
    return {current, candidate: sameSample ? candidate : null, expired, eligible, environment, expiresAt};
  }

  function sensorStatus(reading, now = stationNow()) {
    if (!reading) return 'Missing';
    const expiresAt = Date.parse(reading.measured_at) + reading.max_age_s * 1000;
    if (reading.stale_now || reading.quality === 'stale' || now > expiresAt) return 'Stale';
    if (reading.quality === 'missing') return 'Missing';
    const valid = reading.valid === true && reading.quality === 'fresh' && !reading.error;
    return valid && Number.isFinite(expiresAt) ? 'Fresh' : 'Invalid';
  }

  function envFields(snapshot) {
    const local = station?.sensors?.environment;
    return Object.fromEntries(['temperature_c', 'humidity_pct'].map(key => {
      const field = snapshot.environment?.measurements?.[key];
      const usable = field?.fresh === true && Number.isFinite(field.value)
        && (field.fallback || (local && sensorStatus(local) !== 'Stale'));
      return [key, usable ? field : null];
    }));
  }

  function environmentalSource(fields, environment) {
    const readings = Object.values(fields).filter(Boolean);
    if (!readings.length) return [UNAVAILABLE, 'unknown'];
    const localName = station?.mode === 'simulation' ? 'Simulated sensor' : 'Local DHT11';
    if (readings.some(field => field.fallback)) {
      return [readings.some(field => !field.fallback) ? 'Local + Open-Meteo' : 'Open-Meteo estimate', 'caution'];
    }
    return [localName, environment?.local_quality === 'fresh' ? 'good' : 'caution'];
  }

  function environmentalValue(field) {
    return field ? number(field.value, field.unit) : UNAVAILABLE;
  }

  function renderStation(snapshot) {
    const {current, expired, candidate, eligible, environment} = snapshot;
    const condition = eligible ? current.state : 'unknown';
    const score = eligible ? scoreText(current) : UNAVAILABLE;
    setPill('classification-state', score, condition);
    setText('live-factor-badge', score);
    $('classification-banner').dataset.tone = condition;
    setPill('monitoring-freshness', expired ? 'Stale' : current ? 'Fresh' : UNAVAILABLE,
      expired ? 'caution' : current ? 'good' : 'unknown');
    setText('classification-valid-until', eligible ? `Valid until ${time(current.valid_until, true)}` : '');
    setText('classification-time', current || (!candidate && station?.sample_id) ? time(station?.timestamp, true) : DASH);
    setText('readings-timestamp', expired ? `Last sample ${time(station?.timestamp, true)}` : '');
    setText('classification-kpi-note', '');
    setText('classification-note', expired ? `Last known: ${scoreText(candidate)} · ${time(candidate.sample_timestamp, true)}`
      : eligible ? ({good: 'Conditions fall within the good range.', caution: 'Local factors raise the trail condition to caution.',
        poor: 'Local factors raise the trail condition to poor.'})[condition]
        : current ? 'This sample cannot be classified.' : 'Waiting for a paired station sample.');

    const factors = current?.factors;
    const moisture = factors?.soil_moisture;
    const water = factors?.surface_water;
    const tilt = factors?.inclination;
    const factorTone = factor => ['good', 'caution', 'poor', 'poor'][factor?.severity] || 'unknown';
    setPill('factor-moisture', title(moisture?.condition), factorTone(moisture));
    setPill('factor-water', title(water?.condition), factorTone(water));
    setPill('factor-inclination', tilt ? `${number(tilt.calibrated_tilt_deg, '°')} · ${title(tilt.condition)}` : UNAVAILABLE, factorTone(tilt));
    const reasons = Array.isArray(current?.reason_codes) && current.reason_codes.length ? current.reason_codes : [DASH];
    $('classification-reasons').replaceChildren(...reasons.map(reason => {
      const item = document.createElement('li');
      item.textContent = reason;
      return item;
    }));

    const sensors = station?.sensors || {};
    const fields = envFields(snapshot);
    const [source] = environmentalSource(fields, environment);
    setText('monitoring-env-source', source);
    setText('monitoring-env-note', Object.values(fields).filter(Boolean).length === 1 ? 'One available measurement' : '');
    const readingRows = [
      ['moisture', sensors.moisture, 'raw', 'ADC', moisture],
      ['water', sensors.water, 'raw', 'ADC', water],
      ['tilt', sensors.accelerometer, 'tilt_deg', '°'],
      ['button', sensors.button, 'pressed'],
    ];
    for (const [key, record, field, unit, factor] of readingRows) {
      const quality = sensorStatus(record);
      const value = quality === 'Fresh' ? record?.values?.[field] : null;
      const reading = key === 'button'
        ? (typeof value === 'boolean' ? (value ? 'Pressed' : 'Not pressed') : UNAVAILABLE)
        : number(value, unit);
      const differs = Boolean(factor?.condition && Number.isFinite(value));
      setText(`reading-${key}`, differs ? title(factor.condition) : reading);
      setText(`reading-${key}-detail`, differs ? reading : quality !== 'Fresh' && station ? quality : '');
    }
    for (const [key, field] of [['temperature', fields.temperature_c], ['humidity', fields.humidity_pct]]) {
      setText(`reading-${key}`, environmentalValue(field));
      setText(`reading-${key}-detail`, field?.fallback ? 'Open-Meteo estimate'
        : field ? (station?.mode === 'simulation' ? 'Simulated sensor' : 'Local DHT11')
          : station ? sensorStatus(sensors.environment) : '');
    }
    $('weather-attribution').hidden = !Object.values(fields).some(field => field?.fallback);
  }

  function captureValues(classification, temperature, humidity) {
    const factors = classification?.factors;
    return [
      scoreText(classification), title(factors?.soil_moisture?.condition), title(factors?.surface_water?.condition),
      number(factors?.inclination?.calibrated_tilt_deg, '°'), temperature, humidity,
    ];
  }

  function renderTrailSummary() {
    const summary = trail?.summary;
    const distribution = summary?.distribution;
    const tone = CONDITIONS.includes(summary?.state) ? summary.state : 'unknown';
    const global = scoreText(summary, tone === 'poor' ? 'Poor · partial' : UNAVAILABLE);
    setPill('trail-global-state', global, tone);
    setText('trail-global-note', !summary ? 'Recorded summary unavailable' : summary.score !== null && summary.score !== undefined
      ? 'Recorded GTCI' : Number.isFinite(summary.worst_known_score) ? `Worst recorded score ${summary.worst_known_score}/4` : 'Waiting for captures');
    setText('trail-recorded-count', Number.isInteger(summary?.recorded_count) && Number.isInteger(summary?.total_count)
      ? `${summary.recorded_count} / ${summary.total_count}` : DASH);
    setText('trail-distribution', distribution
      ? [...CONDITIONS, 'unknown'].map(key => `${distribution[key] ?? DASH} ${key}`).join(' · ') : '');
    const affected = ['poor', 'caution', 'unknown'].find(key => summary?.[`first_${key}`]);
    const first = summary?.[`first_${affected}`];
    const firstPoint = points.find(point => point.point_id === first?.point_id);
    setText('trail-first-point-title', affected ? `First ${affected} point` : 'First affected point');
    setText('trail-first-point-distance', first ? number(first.distance_m, 'm') : DASH);
    setText('trail-first-point-name', firstPoint ? label(firstPoint) : summary && !first ? 'No affected points' : '');
    const lastCapture = Math.max(...points.map(point => Date.parse(point.capture?.captured_at)).filter(Number.isFinite));
    setText('trail-last-update', Number.isFinite(lastCapture) ? time(lastCapture) : DASH);
    setText('trail-demo-context', 'Recorded demonstration · Single station');
    $('trail-reset-btn').disabled = pendingAction || !(summary?.recorded_count > 0);
    $('trail-reset-confirm-btn').disabled = $('trail-reset-btn').disabled;
  }

  function renderSelectedPoint(snapshot = liveSnapshot()) {
    const point = points.find(item => item.point_id === selectedId);
    const capture = point?.capture;
    const recorded = capture?.classification;
    const local = capture?.sample?.sensors?.environment;
    const recordedEnv = local?.valid === true && local.quality === 'fresh' ? local.values : null;
    const liveEnv = envFields(snapshot);
    const liveValue = field => field?.fallback ? `${environmentalValue(field)} · Open-Meteo` : environmentalValue(field);
    setText('selected-point-title', point ? `${String(point.ordinal).padStart(2, '0')} · ${label(point)}` : 'Trail points unavailable');
    setText('selected-point-meta', point ? `${number(point.distance_m, 'm')} from entrance` : DASH);
    setPill('selected-point-badge', recorded ? title(recorded.state) : 'Unknown', recorded?.state);
    setText('recorded-capture-time', !capture ? 'No capture' : capture.captured_at ? time(capture.captured_at) : 'Capture time unavailable');
    const record = captureValues(recorded, number(recordedEnv?.temperature_c, '°C'), number(recordedEnv?.humidity_pct, '%RH'));
    const live = captureValues(snapshot.current, liveValue(liveEnv.temperature_c), liveValue(liveEnv.humidity_pct));
    COMPARISON_FIELDS.forEach((key, index) => {
      setText(`rec-${key}`, capture ? record[index] : DASH);
      setText(`live-${key}`, snapshot.current ? live[index] : DASH);
    });
    const assigned = points.find(item => item.capture?.sample?.sample_id === snapshot.current?.sample_id && item.capture?.sample);
    const sameCapture = Boolean(assigned && assigned.point_id === selectedId);
    setText('live-preview-status', assigned ? (sameCapture ? 'Already recorded here' : `Recorded at ${label(assigned)}`)
      : snapshot.eligible ? 'Fresh' : snapshot.expired ? 'Stale' : UNAVAILABLE);
    const button = $('trail-capture-btn');
    button.disabled = pendingAction || !point || !snapshot.eligible || Boolean(assigned);
    button.toggleAttribute('data-replace', Boolean(capture));
    setText('capture-label', capture ? 'Replace capture' : 'Save capture');
  }

  function renderHealth(snapshot) {
    const cachedTooOld = Number.isFinite(health?.stale_after_seconds)
      && stationNow() > Date.parse(health.collected_at) + health.stale_after_seconds * 1000;
    const stale = health?.stale || health?.status === 'stale' || cachedTooOld;
    const services = health?.services;
    const collector = services?.collector;
    const process = collector?.status;
    const acquisition = collector?.acquisition_status;
    const collectorStatus = process === 'stopped' ? ['Stopped', 'poor']
      : acquisition === 'stale' ? ['Stale', 'caution']
        : process === 'running' && acquisition === 'operational' ? ['Running', 'good']
          : acquisition === 'operational' ? ['Acquiring', 'caution']
            : process === 'running' ? ['Degraded', 'caution'] : [UNAVAILABLE, 'unknown'];
    const sqlite = services?.sqlite;
    const mqtt = services?.mqtt;
    const api = services?.api;
    const storageStatus = sqlite?.readable === true && sqlite?.persistence_status === 'stale' ? ['Stale', 'caution']
      : sqlite?.readable === true && sqlite?.persistence_status === 'operational' && sqlite.status === 'operational'
        ? ['Healthy', 'good'] : [UNAVAILABLE, 'unknown'];
    const publisherFault = ['failed', 'disconnected', 'stale'].includes(mqtt?.publisher_status);
    const rows = [
      ['collector', collectorStatus, process || acquisition
        ? `Process ${title(process).toLowerCase()} · acquisition ${title(acquisition).toLowerCase()}` : ''],
      ['api', api?.status === 'running' ? ['Running', 'good'] : [title(api?.status), 'unknown'], api?.pid ? `PID ${api.pid}` : ''],
      ['mqtt', mqtt?.enabled === false ? ['Disabled', 'unknown'] : mqtt?.enabled === true && mqtt?.status === 'reachable'
        ? ['Reachable', 'good'] : [UNAVAILABLE, 'unknown'], mqtt?.enabled ? `Publisher ${title(mqtt.publisher_status).toLowerCase()}` : ''],
      ['storage', storageStatus, sqlite?.last_persisted_at ? `Last write ${time(sqlite.last_persisted_at)}` : ''],
    ];
    for (const [key, status, detail] of rows) {
      const [value, tone] = stale && status[1] !== 'unknown' ? ['Stale', 'caution'] : status;
      if (key === 'mqtt' && !stale && value === 'Reachable' && publisherFault) {
        setPill('health-top-mqtt', 'Degraded', 'caution');
      } else {
        setPill(`health-top-${key}`, value, tone);
      }
      setPill(`service-${key}`, value, tone);
      setText(`service-${key}-detail`, stale ? '' : detail);
    }
    const metrics = health?.metrics;
    const cpu = metrics?.cpu_load;
    setText('resource-title', station?.mode === 'simulation' || health?.mode === 'simulation' ? 'Simulation host resources' : 'Raspberry Pi resources');
    setText('health-metrics', health?.collected_at ? `Probe ${time(health.collected_at, true)}${stale ? ' · Stale' : ''}` : '');
    for (const [key, entry, value, unit, detail] of [
      ['cpu', cpu, cpu?.cpu_percent, '%', ''],
      ['temperature', metrics?.cpu_temperature, metrics?.cpu_temperature?.celsius, '°C', ''],
      ['memory', metrics?.memory, metrics?.memory?.used_percent, '%', resourceDetail(metrics?.memory, 'mb')],
      ['disk', metrics?.disk, metrics?.disk?.used_percent, '%', resourceDetail(metrics?.disk, 'gb')],
    ]) {
      const usable = !stale && entry?.available === true && !entry?.stale && Number.isFinite(value);
      setText(`device-${key}`, usable ? number(value, unit) : stale || entry?.stale ? 'Stale' : UNAVAILABLE);
      setText(`detail-${key}`, usable ? detail : '');
      const meter = $(`meter-${key}`);
      if (meter) {
        meter.style.width = usable ? `${Math.max(0, Math.min(100, value))}%` : '0';
        meter.parentElement.toggleAttribute('data-unavailable', !usable);
      }
    }
    setText('device-uptime', stale ? 'Stale' : metrics?.uptime?.available && !metrics.uptime.stale
      ? metrics.uptime.uptime_formatted || UNAVAILABLE : UNAVAILABLE);
    setText('latest-acquisition', stale ? 'Stale probe' : time(collector?.last_cycle_at || station?.timestamp, true));
    setText('health-state', stale ? 'Health probe is stale' : `Overall health · ${title(health?.status === 'ok' ? 'operational' : health?.status)}`);
    setText('health-demo-note', Number.isInteger(trail?.summary?.recorded_count)
      ? `Recorded demonstration · ${trail.summary.recorded_count} / ${trail.summary.total_count} points` : 'Recorded trail coverage unavailable');
    const fields = envFields(snapshot);
    const [source, tone] = environmentalSource(fields, snapshot.environment);
    setText('health-env-primary', source);
    $('health-env-primary').parentElement.dataset.tone = tone;
    const local = sensorStatus(station?.sensors?.environment);
    const weather = snapshot.environment?.weather_status;
    setText('health-env-fallback', `Local DHT11: ${station?.mode === 'simulation' ? 'simulated · ' : ''}${local.toLowerCase()} · Open-Meteo: ${title(weather).toLowerCase()}`);
    const times = Object.values(fields).map(field => Date.parse(field?.observed_at)).filter(Number.isFinite);
    setText('health-env-updated', times.length ? `Last environmental update: ${time(Math.max(...times))}` : 'No fresh environmental observation');
  }

  function resourceDetail(metricData, suffix) {
    const used = metricData?.[`used_${suffix}`];
    const total = metricData?.[`total_${suffix}`];
    return Number.isFinite(used) && Number.isFinite(total)
      ? `${number(used)} / ${number(total, metricData.unit)}` : '';
  }

  function renderAnalytics() {
    const spec = METRICS[metric];
    const series = Array.isArray(analytics?.series) ? analytics.series : [];
    const usable = analytics && Array.isArray(analytics.series) && analytics.cycle_count === series.length;
    const range = analytics?.time_range;
    setText('history-count', usable ? `${series.length} / ${analytics.window_size} cycles` : UNAVAILABLE);
    setText('analytics-window-range', usable && range?.start && range?.end
      ? `${time(range.start, true)} → ${time(range.end, true)} · ${number(range.duration_seconds, 's')}` : '');
    const thresholds = spec.thresholds && Array.isArray(analytics?.thresholds?.[spec.thresholds])
      ? analytics.thresholds[spec.thresholds].filter(Number.isFinite) : [];
    const legend = $('chart-legend');
    const legendLabel = document.createElement('strong');
    legendLabel.textContent = spec.unit ? `${spec.label} (${spec.unit})` : spec.label;
    const gap = document.createElement('span');
    gap.textContent = 'Gaps represent unusable observations';
    legend.replaceChildren(legendLabel, gap);
    if (spec.thresholds) {
      const thresholdLabel = document.createElement('span');
      thresholdLabel.textContent = thresholds.length > 0
        ? `Thresholds: ${thresholds.map(value => number(value, spec.unit)).join(' · ')}` : 'Thresholds unavailable for the latest cycle';
      legend.append(thresholdLabel);
    }

    const canvas = $('history-chart');
    canvas.hidden = !usable || !series.length;
    $('history-empty').hidden = !canvas.hidden;
    setText('history-empty', usable ? 'No acquisition cycles yet.' : 'Recent analytics unavailable.');
    if (activeView === 'monitoring' && !canvas.hidden) drawChart(canvas, series, spec, thresholds);

    const stats = metric === 'ltci' ? analytics?.ltci : metric === 'water'
      ? analytics?.surface_water : analytics?.metrics?.[spec.key];
    const dist = stats?.distribution;
    const valid = stats?.valid_count;
    const missing = stats?.excluded_count;
    const rows = [
      ['Valid observations', Number.isInteger(valid) ? `${valid} / ${series.length}` : DASH],
      ['Excluded', Number.isInteger(missing) ? missing : DASH],
    ];
    if (metric === 'ltci') {
      rows.push(...CONDITIONS.map(key => [title(key), dist?.[key] ?? DASH]));
    } else if (metric === 'water') {
      rows.push(['Water detected', number(stats?.detected_percent, '%')]);
    } else {
      rows.push(['Mean', number(stats?.mean, spec.unit)]);
      if (metric === 'inclination') rows.push(['Maximum', number(stats?.max, spec.unit)]);
    }
    $('analytics-content').replaceChildren(...(usable ? rows : [['Statistics', UNAVAILABLE]]).map(([name, value]) => {
      const row = document.createElement('div');
      const term = document.createElement('dt');
      const detail = document.createElement('dd');
      term.textContent = name;
      detail.textContent = value;
      row.append(term, detail);
      return row;
    }));
  }

  function drawChart(canvas, series, spec, thresholds) {
    const width = Math.round(canvas.clientWidth);
    const height = Math.round(canvas.clientHeight);
    if (!width || !height) return;
    const chart = canvas.getContext('2d');
    const ratio = window.devicePixelRatio || 1;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    chart.setTransform(ratio, 0, 0, ratio, 0, 0);
    const ordered = series.map(point => ({timestamp: Date.parse(point.timestamp), value: point[spec.key]})).reverse();
    const dates = ordered.map(point => point.timestamp).filter(Number.isFinite);
    if (!dates.length) return;
    const start = dates[0];
    const end = dates.at(-1);
    const values = ordered.map(point => point.value).filter(Number.isFinite).concat(thresholds);
    const observedMin = values.length ? Math.min(...values) : 0;
    const observedMax = values.length ? Math.max(...values) : 1;
    const padding = Math.max(1, (observedMax - observedMin) * .15);
    const [min, max] = spec.range || [Math.floor(observedMin - padding), Math.ceil(observedMax + padding)];
    const left = 39;
    const right = width - 18;
    const bottom = height - 23;
    const top = 9;
    const x = stamp => end === start ? (left + right) / 2 : left + (stamp - start) / (end - start) * (right - left);
    const y = value => bottom - (value - min) / (max - min) * (bottom - top);
    chart.font = '12px system-ui';
    chart.textAlign = 'right';
    chart.fillStyle = '#4d5b62';
    chart.strokeStyle = '#dce4e4';
    const intervals = spec.key === 'surface_water' ? 1 : 4;
    for (let index = 0; index <= intervals; index += 1) {
      const value = min + (max - min) * index / intervals;
      const coordinate = y(value);
      chart.beginPath();
      chart.moveTo(left, coordinate);
      chart.lineTo(right, coordinate);
      chart.stroke();
      chart.fillText(spec.key === 'surface_water' ? (value ? 'Yes' : 'No') : String(Math.round(value * 10) / 10),
        left - 6, coordinate + 4);
    }
    chart.setLineDash([5, 4]);
    chart.strokeStyle = '#859982';
    for (const threshold of thresholds) {
      if (threshold < min || threshold > max) continue;
      chart.beginPath();
      chart.moveTo(left, y(threshold));
      chart.lineTo(right, y(threshold));
      chart.stroke();
    }
    chart.setLineDash([]);
    chart.save();
    chart.beginPath();
    chart.rect(left - 2, top - 4, right - left + 4, bottom - top + 8);
    chart.clip();
    chart.strokeStyle = '#2c8820';
    chart.fillStyle = '#2c8820';
    chart.lineWidth = 2.4;
    chart.beginPath();
    let previous = null;
    for (const {timestamp, value} of ordered) {
      if (!Number.isFinite(value) || !Number.isFinite(timestamp)) {
        previous = null;
        continue;
      }
      const horizontal = x(timestamp);
      const vertical = y(value);
      chart.fillRect(horizontal - 1.4, vertical - 1.4, 2.8, 2.8);
      if (previous === null) chart.moveTo(horizontal, vertical);
      else {
        if (spec.step) chart.lineTo(horizontal, previous);
        chart.lineTo(horizontal, vertical);
      }
      previous = vertical;
    }
    chart.stroke();
    chart.restore();
    chart.fillStyle = '#4d5b62';
    const stops = end === start ? [0] : width > 460 ? [0, .25, .5, .75, 1] : [0, 1];
    for (const stop of stops) {
      const stamp = start + (end - start) * stop;
      chart.textAlign = end === start ? 'center' : stop === 0 ? 'left' : stop === 1 ? 'right' : 'center';
      chart.fillText(axisTime(stamp), x(stamp), height - 4);
    }
  }

  const MAP_WIDTH = 700;
  const MAP_HEIGHT = 580;
  const mapView = {x: 0, y: 0, zoom: 1};
  let drag;
  let ignoreMapClick = false;
  let markerNodes = new Map();
  let topology;
  let leaflet;
  let osmMap;
  let osmLines;
  let osmMarkers = new Map();
  let osmTopology;
  let mapMode = 'offline';

  function pointTone(point) {
    const value = point.capture?.classification?.state;
    return CONDITIONS.includes(value) ? value : 'unknown';
  }

  function selectPoint(id) {
    selectedId = id;
    updateMarkers();
    renderSelectedPoint();
  }

  function svgNode(tag, attributes) {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    return element;
  }

  function updatePointList() {
    const signature = JSON.stringify(points.map(point => [point.point_id, point.distance_m]));
    if (signature !== topology) {
      topology = signature;
      const route = $('trail-route');
      const markers = $('trail-markers');
      const list = $('trail-point-list');
      const totalLength = route.getTotalLength();
      const lastDistance = points.at(-1)?.distance_m;
      markers.replaceChildren();
      list.replaceChildren();
      markerNodes = new Map();
      for (const point of points) {
        const fraction = lastDistance > 0 ? Math.max(0, Math.min(1, point.distance_m / lastDistance)) : 0;
        const {x, y} = route.getPointAtLength(fraction * totalLength);
        const group = svgNode('g', {class: 'map-node', transform: `translate(${x} ${y})`, tabindex: 0, role: 'button'});
        const text = svgNode('text', {x: 38, y: 6});
        text.textContent = label(point);
        group.append(
          svgNode('circle', {r: 25, class: 'marker-halo'}),
          svgNode('circle', {r: 14, class: 'marker-dot'}),
          svgNode('rect', {x: 24, y: -19, width: 96 + Math.max(0, label(point).length - 7) * 11,
            height: 38, rx: 12, class: 'marker-label'}),
          text,
        );
        group.addEventListener('click', () => { if (!ignoreMapClick) selectPoint(point.point_id); });
        group.addEventListener('keydown', event => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            selectPoint(point.point_id);
          }
        });
        markers.append(group);
        const option = document.createElement('option');
        option.value = point.point_id;
        option.textContent = `${label(point)} · ${number(point.distance_m, 'm')}`;
        list.append(option);
        markerNodes.set(point.point_id, group);
      }
    }
    $('trail-point-list').disabled = points.length === 0;
    updateMarkers();
  }

  function updateMarkers() {
    $('trail-point-list').value = selectedId || '';
    for (const point of points) {
      const group = markerNodes.get(point.point_id);
      const selected = point.point_id === selectedId;
      const tone = pointTone(point);
      group.dataset.tone = tone;
      group.setAttribute('aria-pressed', String(selected));
      group.setAttribute('aria-label', `${label(point)}, ${number(point.distance_m, 'm')}, ${title(tone)}`);
    }
    if (!osmMap) return;
    const coordinates = points.filter(point => Number.isFinite(point.latitude) && Number.isFinite(point.longitude));
    const signature = JSON.stringify(coordinates.map(point => [point.point_id, point.latitude, point.longitude]));
    if (signature !== osmTopology) {
      const firstView = !osmMap.getZoom();
      osmTopology = signature;
      osmLines.clearLayers();
      osmMarkers.clear();
      const positions = coordinates.map(point => [point.latitude, point.longitude]);
      leaflet.polyline(positions, {color: '#548934', weight: 5}).addTo(osmLines);
      for (const point of coordinates) {
        const marker = leaflet.circleMarker([point.latitude, point.longitude], {fillOpacity: 1}).addTo(osmLines);
        marker.on('click', () => selectPoint(point.point_id));
        marker.bindTooltip(label(point));
        osmMarkers.set(point.point_id, marker);
      }
      if (firstView && positions.length) osmMap.fitBounds(positions, {padding: [28, 28], maxZoom: 17});
    }
    for (const point of coordinates) {
      const marker = osmMarkers.get(point.point_id);
      marker.setRadius(point.point_id === selectedId ? 11 : 8);
      marker.setStyle({color: '#fff', weight: 3, fillColor: COLORS[pointTone(point)]});
      marker.setTooltipContent(`${label(point)} · ${title(pointTone(point))}`);
    }
  }

  function updateMapView() {
    const width = MAP_WIDTH / mapView.zoom;
    const height = MAP_HEIGHT / mapView.zoom;
    mapView.x = Math.min(MAP_WIDTH - width, Math.max(0, mapView.x));
    mapView.y = Math.min(MAP_HEIGHT - height, Math.max(0, mapView.y));
    $('trail-schematic').setAttribute('viewBox', `${mapView.x} ${mapView.y} ${width} ${height}`);
    $('map-zoom-out').disabled = mapView.zoom === 1;
    $('map-zoom-in').disabled = mapView.zoom === 3;
  }

  function zoomMap(factor, x = .5, y = .5) {
    const next = Math.min(3, Math.max(1, mapView.zoom * factor));
    mapView.x += x * MAP_WIDTH * (1 / mapView.zoom - 1 / next);
    mapView.y += y * MAP_HEIGHT * (1 / mapView.zoom - 1 / next);
    mapView.zoom = next;
    updateMapView();
  }

  function wireMap() {
    const svg = $('trail-schematic');
    $('trail-point-list').addEventListener('change', event => selectPoint(event.target.value));
    $('map-zoom-in').addEventListener('click', () => zoomMap(1.25));
    $('map-zoom-out').addEventListener('click', () => zoomMap(.8));
    $('map-reset').addEventListener('click', () => zoomMap(1 / mapView.zoom));
    $('toggle-map').addEventListener('click', toggleOsm);
    svg.addEventListener('wheel', event => {
      if (!event.ctrlKey) return;
      event.preventDefault();
      const box = svg.getBoundingClientRect();
      zoomMap(event.deltaY < 0 ? 1.15 : 1 / 1.15, (event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height);
    }, {passive: false});
    svg.addEventListener('pointerdown', event => {
      ignoreMapClick = false;
      if (mapView.zoom <= 1 || event.button !== 0 || !event.isPrimary) return;
      drag = {id: event.pointerId, x: event.clientX, y: event.clientY, mapX: mapView.x, mapY: mapView.y};
    });
    svg.addEventListener('pointermove', event => {
      if (!drag || drag.id !== event.pointerId) return;
      const dx = event.clientX - drag.x;
      const dy = event.clientY - drag.y;
      if (!ignoreMapClick && Math.hypot(dx, dy) < 4) return;
      if (!ignoreMapClick) svg.setPointerCapture(event.pointerId);
      ignoreMapClick = true;
      svg.classList.add('dragging');
      mapView.x = drag.mapX - dx * MAP_WIDTH / (svg.clientWidth * mapView.zoom);
      mapView.y = drag.mapY - dy * MAP_HEIGHT / (svg.clientHeight * mapView.zoom);
      updateMapView();
    });
    for (const name of ['pointerup', 'pointercancel', 'pointerleave', 'lostpointercapture']) {
      svg.addEventListener(name, event => {
        if (event.pointerId === drag?.id) {
          drag = null;
          svg.classList.remove('dragging');
        }
      });
    }
    updateMapView();
  }

  function loadAsset(tag, attributes) {
    return new Promise((resolve, reject) => {
      const element = Object.assign(document.createElement(tag), attributes);
      const timer = window.setTimeout(() => {
        element.remove();
        reject(new Error('Map asset timed out'));
      }, 4500);
      element.onload = () => { window.clearTimeout(timer); resolve(); };
      element.onerror = () => { window.clearTimeout(timer); element.remove(); reject(new Error('Map asset unavailable')); };
      document.head.append(element);
    });
  }

  function showOffline(message = '') {
    mapMode = 'offline';
    $('trail-map').hidden = true;
    $('trail-offline-fallback').hidden = false;
    $('toggle-map').textContent = 'OpenStreetMap';
    setText('map-status-note', message);
  }

  async function toggleOsm() {
    if (mapMode === 'osm') {
      showOffline();
      return;
    }
    if (!points.some(point => Number.isFinite(point.latitude) && Number.isFinite(point.longitude))) {
      setText('map-status-note', 'Trail coordinates unavailable.');
      return;
    }
    const button = $('toggle-map');
    button.disabled = true;
    setText('map-status-note', 'Loading OpenStreetMap…');
    try {
      if (!leaflet) {
        const base = 'https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist';
        await Promise.all([
          loadAsset('link', {rel: 'stylesheet', href: `${base}/leaflet.css`}),
          loadAsset('script', {src: `${base}/leaflet.js`}),
        ]);
        leaflet = window.L;
      }
      mapMode = 'osm';
      $('trail-map').hidden = false;
      $('trail-offline-fallback').hidden = true;
      button.textContent = 'Illustrated map';
      setText('map-status-note', '');
      if (!osmMap) {
        osmMap = leaflet.map('trail-map');
        const tiles = leaflet.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
          {maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'});
        tiles.on('tileerror', () => {
          if (mapMode === 'osm') {
            showOffline('Map tiles unavailable. Showing the illustrated map.');
            osmMap.remove();
            osmMap = null;
            osmTopology = null;
          }
        });
        tiles.addTo(osmMap);
        osmLines = leaflet.layerGroup().addTo(osmMap);
      }
      osmMap.invalidateSize({pan: false});
      updateMarkers();
    } catch {
      showOffline('OpenStreetMap unavailable. Showing the illustrated map.');
    } finally {
      button.disabled = false;
    }
  }

  function actionMessage(message, tone = 'good') {
    const element = $('trail-action-message');
    element.dataset.tone = tone;
    element.textContent = message;
    element.hidden = !message;
  }

  async function runTrailAction(path, options, success) {
    if (pendingAction) return;
    pendingAction = true;
    renderTrailSummary();
    renderSelectedPoint();
    actionMessage('Updating recorded trail…', 'unknown');
    try {
      await request(path, options);
      if (refreshPromise) await refreshPromise;
      await refresh();
      actionMessage(success);
    } catch (error) {
      actionMessage(error.message || 'Trail update failed.', 'poor');
      if (refreshPromise) await refreshPromise;
      await refresh();
    } finally {
      pendingAction = false;
      renderTrailSummary();
      renderSelectedPoint();
    }
  }

  function renderLive() {
    window.clearTimeout(expiryTimer);
    const snapshot = liveSnapshot();
    renderStation(snapshot);
    renderSelectedPoint(snapshot);
    renderHealth(snapshot);
    const now = stationNow();
    const expiry = [
      snapshot.expiresAt,
      Date.parse(health?.collected_at) + health?.stale_after_seconds * 1000,
      ...Object.values(station?.sensors || {}).map(reading => Date.parse(reading.measured_at) + reading.max_age_s * 1000),
    ].filter(deadline => Number.isFinite(deadline) && deadline >= now);
    if (expiry.length) expiryTimer = window.setTimeout(renderLive, Math.min(...expiry) - now + 5);
  }

  function refresh() {
    if (refreshPromise) return refreshPromise;
    refreshPromise = (async () => {
      const results = await Promise.allSettled([
        request('/measurements?include=snapshot').then(data => {
          const stamp = Date.parse(data?.snapshot_at);
          if (Number.isFinite(stamp)) serverOffset = stamp - Date.now();
          return data;
        }),
        request('/analytics?limit=100'), request('/system/health'), request('/trail/points'),
      ]);
      [station, analytics, health, trail] = results.map(result => result.status === 'fulfilled' ? result.value : null);
      const responseMode = [station, analytics, health, trail].find(data => data?.mode)?.mode;
      const responses = results.filter(result => result.status === 'fulfilled').length;
      const connection = responses === results.length ? ['API online', 'good'] : responses
        ? ['API degraded', 'caution'] : ['API unavailable', 'poor'];
      setPill('connection-indicator', ...connection);
      setPill('mode-indicator', ['simulation', 'hardware'].includes(responseMode) ? title(responseMode) : 'Mode unknown');
      const message = $('global-message');
      const error = results.find(result => result.status === 'rejected');
      message.textContent = error ? 'Some station data is unavailable. The dashboard will retry automatically.' : '';
      message.hidden = !error;
      points = Array.isArray(trail?.points) ? trail.points.map((point, index) => ({...point, ordinal: index + 1})) : [];
      if (points.length && !points.some(point => point.point_id === selectedId)) selectedId = points[0].point_id;
      updatePointList();
      renderTrailSummary();
      renderLive();
      renderAnalytics();
    })().finally(() => { refreshPromise = null; });
    return refreshPromise;
  }

  function showView() {
    const hash = window.location.hash.slice(1);
    activeView = ['monitoring', 'health'].includes(hash) ? hash : 'trail';
    for (const key of ['trail', 'monitoring', 'health']) {
      $(`view-${key}`).hidden = key !== activeView;
      const tab = $(`tab-${key}`);
      if (key === activeView) tab.setAttribute('aria-current', 'page');
      else tab.removeAttribute('aria-current');
    }
    if (activeView === 'monitoring') renderAnalytics();
    if (activeView === 'trail' && mapMode === 'osm') osmMap?.invalidateSize({pan: false});
  }

  document.addEventListener('DOMContentLoaded', () => {
    wireMap();
    showView();
    window.addEventListener('hashchange', showView);
    window.addEventListener('resize', () => { if (activeView === 'monitoring') renderAnalytics(); });
    for (const button of $('analytics-selector').children) {
      button.addEventListener('click', () => {
        metric = button.dataset.metric;
        for (const option of $('analytics-selector').children) option.setAttribute('aria-pressed', String(option === button));
        renderAnalytics();
      });
    }
    $('trail-capture-btn').addEventListener('click', () => {
      const point = points.find(item => item.point_id === selectedId);
      const snapshot = liveSnapshot();
      if (!point || !snapshot.eligible || $('trail-capture-btn').disabled) return;
      const path = `/trail/points/${encodeURIComponent(point.point_id)}/capture`;
      return runTrailAction(path, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({sample_id: snapshot.current.sample_id})},
      `${point.capture ? 'Replaced capture at' : 'Saved capture at'} ${label(point)}.`);
    });
    $('trail-reset-btn').addEventListener('click', () => {
      $('trail-reset-confirm').hidden = false;
      $('trail-reset-confirm-btn').focus();
    });
    $('trail-reset-cancel-btn').addEventListener('click', () => {
      $('trail-reset-confirm').hidden = true;
      $('trail-reset-btn').focus();
    });
    $('trail-reset-confirm-btn').addEventListener('click', () => {
      $('trail-reset-confirm').hidden = true;
      if (!$('trail-reset-confirm-btn').disabled) {
        return runTrailAction('/trail/reset', {method: 'POST'}, 'Recorded trail captures cleared.');
      }
    });
    window.setInterval(refresh, POLL_INTERVAL);
    return refresh();
  });
})();
