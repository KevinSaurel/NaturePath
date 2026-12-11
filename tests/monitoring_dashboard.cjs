// Exercise the shipped polling/render path with Node's built-in test runner.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {test} = require('node:test');
const vm = require('node:vm');

function createHarness(data, {leaflet = null} = {}) {
  class Element {
    children = [];
    dataset = {};
    listeners = {};
    attributes = {};
    style = {};
    disabled = false;
    hidden = false;
    textContent = '';
    className = '';
    append(...items) { this.children.push(...items); }
    replaceChildren(...items) { this.children = items; }
    querySelector() { return this.detail ||= new Element(); }
    newChild() { const child = new Element(); this.append(child); return child; }
    createTHead() { return this.newChild(); }
    createTBody() { return this.newChild(); }
    insertRow() { return this.newChild(); }
    setAttribute(k, v) {
      this.attributes[k] = v;
      if (k === 'data-metric') this.dataset.metric = v;
    }
    addEventListener(type, fn) {
      (this.listeners[type] ||= []).push(fn);
    }
    async click() {
      for (const fn of this.listeners.click || []) await fn();
    }
    getBoundingClientRect() { return {width: 700}; }
    getContext() { return new Proxy({}, {get: () => () => {}}); }
    set innerHTML(_) { throw Error('API rendering must use text nodes'); }
  }

  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };

  // Pre-populate variable selector buttons as in monitoring.html
  const selector = element('analytics-selector');
  for (const metric of ['ltci', 'moisture', 'water', 'inclination', 'temperature', 'humidity']) {
    const btn = new Element();
    btn.dataset.metric = metric;
    selector.append(btn);
  }

  let start, poll;
  const document = {
    getElementById: element,
    createElement: () => new Element(),
    createElementNS: () => new Element(),
    addEventListener: (_, fn) => { start = fn; },
  };
  const window = {
    L: leaflet,
    addEventListener() {},
    clearTimeout() {},
    setTimeout() {},
    setInterval(fn) { poll = fn; },
  };

  const requests = [];
  const fetch = async (path, options = {}) => {
    const route = path.slice('/api/v1/'.length);
    requests.push({route, method: options.method || 'GET', body: options.body || null});
    if (options.method === 'PUT' && route.startsWith('trail/points/')) {
      const handler = data['PUT ' + route];
      if (!handler) throw Error('missing PUT handler');
      const result = handler(JSON.parse(options.body));
      if (result.error) return {ok: false, status: result.status || 409, json: async () => result};
      return {ok: true, status: 200, json: async () => result};
    }
    if (options.method === 'POST' && route === 'trail/reset') {
      const result = data['POST trail/reset']();
      return {ok: true, status: 200, json: async () => result};
    }
    const value = data[route];
    if (!value) throw Error('offline');
    return {ok: true, status: 200, json: async () => value};
  };

  vm.runInNewContext(readFileSync('src/naturepath/static/monitoring.js', 'utf8'), {window, document, fetch});
  return {element, start: () => start(), poll: () => poll(), requests};
}

test('partial API responses preserve provenance, expiry, quality and unavailable metrics', async () => {
  const observed = '2020-01-01T10:00:00Z';
  const reading = {quality: 'stale', valid: false, error: 'expired ADC', measured_at: observed};
  const field = {value: 0, unit: '°C', observed_at: observed, fresh: true, fallback: true};
  const points = [
    {point_id: 'entrance', label: 'Entrance', latitude: 43.27, longitude: -2.94, distance_m: 0, capture: null},
    {point_id: 'meadow', label: 'Meadow', latitude: 43.271, longitude: -2.939, distance_m: 150, capture: null},
    {point_id: 'stream', label: 'Stream crossing', latitude: 43.272, longitude: -2.938, distance_m: 310, capture: null},
    {point_id: 'ridge', label: 'Ridge', latitude: 43.273, longitude: -2.937, distance_m: 480, capture: null},
    {point_id: 'lookout', label: 'Lookout', latitude: 43.274, longitude: -2.936, distance_m: 650, capture: null},
  ];
  const data = {
    status: {current: {state: 'poor', score: 4, valid_until: observed}},
    measurements: {sensors: {moisture: reading}},
    'history?limit=100': {cycles: [{sample: {timestamp: observed, sensors: {moisture: reading}}}]},
    environment: {local_quality: 'invalid', weather_status: 'available', measurements: {
      temperature_c: field, humidity_pct: {...field, value: 55, unit: '%RH', fallback: false},
    }},
    'system/health': {
      status: 'degraded',
      metrics: {
        cpu_temperature: {available: true, celsius: null},
        cpu_load: {available: false, cpu_percent: null, load_1m: 1, load_5m: 2, load_15m: 3},
        uptime: {available: true, uptime_formatted: '2h 15m'},
      },
      services: {mqtt: {enabled: false, status: 'disabled', publisher_status: 'disabled'}},
    },
    'analytics?limit=100': {
      window_status: 'partial', cycle_count: 1, window_size: 100,
      ltci: {distribution: {good: 0, caution: 0, poor: 0, unavailable: 1}, valid_count: 0, excluded_count: 1},
      surface_water: {detected_count: 0, valid_count: 0, detected_percent: null},
      metrics: {soil_moisture_raw: {available: false, valid_count: 0, total_cycles: 1}},
    },
    'trail/points': {mode: 'simulation', points},
    'trail/summary': {
      mode: 'simulation', context: 'recorded_demo', score: null, state: 'unavailable',
      worst_known_score: null, recorded_count: 0, total_count: 5,
      distribution: {good: 0, caution: 0, poor: 0, unknown: 5},
      first_poor: null, first_caution: null, first_unknown: {point_id: 'entrance', distance_m: 0},
    },
  };

  const {element, start, poll} = createHarness(data);
  start();
  await new Promise(resolve => setImmediate(resolve));

  assert.equal(element('classification-state').textContent, 'UNAVAILABLE');
  assert.equal(element('classification-score').textContent, '—');
  assert.match(element('classification-note').textContent, /last known.*POOR.*4/);
  assert.match(element('environment-temperature').textContent, /0 °C · Open-Meteo estimate/);
  assert.match(element('environment-humidity').textContent, /55 %RH · Local DHT11/);
  assert.match(element('environment-status').textContent, /Warning: estimated weather/);
  assert.equal(element('device-cpu-temp').textContent, 'Unavailable');
  assert.match(element('device-cpu-load').textContent, /Unavailable.*1 \/ 2 \/ 3/);
  assert.equal(element('device-uptime').textContent, '2h 15m');
  assert.equal(element('health-top-mqtt').textContent, 'DISABLED');
  assert.match(element('history-issues').children[0].textContent, /stale.*expired ADC/);
  assert.equal(element('readings-grid').children[0].children.at(-1).textContent, 'expired ADC');
  assert.equal(element('trail-point-list').children.length, 5);
  assert.equal(element('trail-offline-fallback').hidden, false);
  assert.equal(element('trail-recorded-count').textContent, '0 / 5');
  assert.equal(element('connection-indicator').textContent, 'API ONLINE');

  delete data.environment;
  await poll();
  assert.equal(element('connection-indicator').textContent, 'API DEGRADED');
  assert.match(element('environment-temperature').textContent, /Unavailable/);

  for (const key of Object.keys(data)) delete data[key];
  await poll();
  assert.equal(element('connection-indicator').textContent, 'API OFFLINE');
});

test('trail capture enforces matching sample_id, avoids moisture %, supports reset and 6 analytics views', async () => {
  const future = '2099-01-01T10:00:00Z';
  const nowTs = '2026-12-11T17:00:00Z';
  const makeClassification = (sampleId, score = 2, state = 'caution') => ({
    sample_id: sampleId,
    state,
    score,
    evaluated_at: nowTs,
    valid_until: future,
    reason_codes: ['SOIL_DAMP', 'INCLINATION_HIGH'],
    config: {inclination_thresholds_deg: [4, 7, 10], soil_bands_raw: [[895, 1004], [1988, 2092], [2589, 2646]]},
    factors: {
      soil_moisture: {condition: 'DAMP', raw: 2048},
      surface_water: {condition: 'NOT_DETECTED', raw: 2680},
      inclination: {condition: 'HIGH', calibrated_tilt_deg: 8.1},
    },
  });
  const makeSample = (sampleId) => ({
    sample_id: sampleId,
    mode: 'simulation',
    node_id: 'single-pi',
    timestamp: nowTs,
    calibrated_tilt_deg: 8.1,
    sensors: {
      moisture: {valid: true, quality: 'fresh', values: {raw: 2048, millivolts: 1650}, units: {raw: 'count', millivolts: 'mV'}, measured_at: nowTs, age_s: 1},
      water: {valid: true, quality: 'fresh', values: {raw: 2680, millivolts: 2150}, units: {raw: 'count', millivolts: 'mV'}, measured_at: nowTs, age_s: 1},
      environment: {valid: true, quality: 'fresh', values: {temperature_c: 21.5, humidity_pct: 52}, units: {temperature_c: '°C', humidity_pct: '%RH'}, measured_at: nowTs, age_s: 1},
      accelerometer: {valid: true, quality: 'fresh', values: {tilt_deg: 8.1, x_g: 0.1, y_g: 0.1, z_g: 0.98}, units: {tilt_deg: 'deg', x_g: 'g', y_g: 'g', z_g: 'g'}, measured_at: nowTs, age_s: 1},
      button: {valid: true, quality: 'fresh', values: {pressed: false}, units: {}, measured_at: nowTs, age_s: 1},
    },
  });

  const points = [
    {point_id: 'entrance', label: 'Entrance', latitude: 43.27, longitude: -2.94, distance_m: 0, capture: null},
    {point_id: 'meadow', label: 'Meadow', latitude: 43.271, longitude: -2.939, distance_m: 150, capture: null},
  ];
  let summary = {
    mode: 'simulation', context: 'recorded_demo', score: null, state: 'unavailable',
    worst_known_score: null, recorded_count: 0, total_count: 2,
    distribution: {good: 0, caution: 0, poor: 0, unknown: 2},
    first_poor: null, first_caution: null, first_unknown: {point_id: 'entrance', distance_m: 0},
  };

  const data = {
    status: {mode: 'simulation', stale: false, current: makeClassification('sample-A')},
    measurements: makeSample('sample-B'), // mismatched initially
    'history?limit=100': {
      mode: 'simulation',
      cycles: [{sample: makeSample('sample-A'), classification: makeClassification('sample-A')}],
    },
    environment: {
      mode: 'simulation', sample_id: 'sample-A', local_quality: 'fresh', weather_status: 'not_needed',
      measurements: {
        temperature_c: {value: 21.5, unit: '°C', source: 'local', observed_at: nowTs, fresh: true, fallback: false},
        humidity_pct: {value: 52, unit: '%RH', source: 'local', observed_at: nowTs, fresh: true, fallback: false},
      },
    },
    'system/health': {mode: 'simulation', status: 'ok', metrics: {}, services: {}},
    'analytics?limit=100': {
      mode: 'simulation', window_status: 'partial', cycle_count: 1, window_size: 100,
      time_range: {start: nowTs, end: nowTs, duration_seconds: 0},
      ltci: {distribution: {good: 0, caution: 1, poor: 0, unavailable: 0}, valid_count: 1, excluded_count: 0},
      surface_water: {detected_count: 0, valid_count: 1, detected_percent: 0},
      metrics: {
        soil_moisture_raw: {available: true, mean: 2048, unit: 'count', valid_count: 1, total_cycles: 1},
        calibrated_inclination: {available: true, mean: 8.1, max: 8.1, unit: 'deg', valid_count: 1, total_cycles: 1},
        ambient_temperature: {available: true, mean: 21.5, unit: '°C', valid_count: 1, total_cycles: 1},
        ambient_humidity: {available: true, mean: 52, unit: '%RH', valid_count: 1, total_cycles: 1},
      },
    },
    'trail/points': {mode: 'simulation', points},
    'trail/summary': summary,
    'PUT trail/points/entrance/capture': ({sample_id}) => {
      points[0].capture = {
        captured_at: nowTs,
        sample: makeSample(sample_id),
        classification: makeClassification(sample_id, 2, 'caution'),
      };
      summary = {
        mode: 'simulation', context: 'recorded_demo', score: null, state: 'unavailable',
        worst_known_score: 2, recorded_count: 1, total_count: 2,
        distribution: {good: 0, caution: 1, poor: 0, unknown: 1},
        first_poor: null, first_caution: {point_id: 'entrance', distance_m: 0}, first_unknown: {point_id: 'meadow', distance_m: 150},
      };
      data['trail/summary'] = summary;
      return summary;
    },
    'POST trail/reset': () => {
      points[0].capture = null;
      summary = {
        mode: 'simulation', context: 'recorded_demo', score: null, state: 'unavailable',
        worst_known_score: null, recorded_count: 0, total_count: 2,
        distribution: {good: 0, caution: 0, poor: 0, unknown: 2},
        first_poor: null, first_caution: null, first_unknown: {point_id: 'entrance', distance_m: 0},
      };
      data['trail/summary'] = summary;
      return summary;
    },
  };

  const {element, start, poll, requests} = createHarness(data);
  start();
  await new Promise(resolve => setImmediate(resolve));

  // Mismatched sample_id must block capture
  assert.equal(element('trail-capture-btn').disabled, true);
  assert.equal(element('live-preview-status').textContent, 'Syncing…');

  // Matching sample_id enables Save capture and avoids soil moisture %
  data.measurements = makeSample('sample-A');
  await poll();
  assert.equal(element('trail-capture-btn').disabled, false);
  assert.equal(element('trail-capture-btn').textContent, 'Save capture');
  assert.match(element('live-moisture').textContent, /Damp/);
  assert.doesNotMatch(element('live-moisture').textContent, /%/);

  await element('trail-capture-btn').click();
  assert.equal(element('trail-recorded-count').textContent, '1 / 2');
  assert.equal(element('trail-capture-btn').textContent, 'Replace capture');
  assert.equal(element('trail-reset-btn').disabled, false);
  assert.ok(requests.some(r => r.method === 'PUT' && r.route === 'trail/points/entrance/capture'));

  // Reset confirmation workflow
  await element('trail-reset-btn').click();
  assert.equal(element('trail-reset-confirm').hidden, false);
  await element('trail-reset-confirm-btn').click();
  assert.equal(element('trail-recorded-count').textContent, '0 / 2');
  assert.ok(requests.some(r => r.method === 'POST' && r.route === 'trail/reset'));

  // 6 analytics variable tabs
  const tabs = element('analytics-selector').children;
  await tabs[1].click();
  assert.match(element('analytics-content').children[1].children[1].textContent, /2048 count/);
  await tabs[2].click();
  assert.match(element('analytics-content').children[1].children[1].textContent, /0 %/);
  await tabs[3].click();
  assert.match(element('analytics-content').children[1].children[1].textContent, /Mean 8\.10 ° · Max 8\.10 °/);
  await tabs[4].click();
  assert.match(element('analytics-content').children[1].children[1].textContent, /21\.50 °C/);
  await tabs[5].click();
  assert.match(element('analytics-content').children[1].children[1].textContent, /52 %RH/);
});
