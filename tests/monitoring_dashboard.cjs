// Exercise dashboard polling and rendering without adding a DOM dependency.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {test} = require('node:test');
const vm = require('node:vm');

function harness(responses, writes = {}) {
  class Element {
    children = [];
    dataset = {};
    style = {};
    listeners = {};
    attributes = {};
    parentElement = {dataset: {}, toggleAttribute() {}};
    classList = {add() {}, remove() {}};
    textContent = '';
    append(...items) { this.children.push(...items); }
    replaceChildren(...items) { this.children = items; }
    setAttribute(key, value) { this.attributes[key] = value; }
    removeAttribute(key) { delete this.attributes[key]; }
    toggleAttribute(key, value) { this.attributes[key] = value; }
    addEventListener(type, fn) { this.listeners[type] = fn; }
    trigger(type = 'click', event = {}) { return this.listeners[type]?.(event); }
    getTotalLength() { return 100; }
    getPointAtLength(distance) { return {x: distance, y: 0}; }
    focus() {}
    set innerHTML(_) { throw Error('API rendering must use text nodes'); }
  }

  const elements = new Map();
  const element = id => {
    if (id === 'meter-temperature') return null;
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  const metrics = ['ltci', 'moisture', 'water', 'inclination', 'temperature', 'humidity'];
  for (const metric of metrics) {
    const button = new Element();
    button.dataset.metric = metric;
    element('analytics-selector').append(button);
  }

  let start, poll;
  const document = {
    getElementById: element,
    createElement: () => new Element(),
    createElementNS: () => new Element(),
    addEventListener: (_, fn) => { start = fn; },
  };
  const window = {
    location: {hash: '#trail'},
    addEventListener() {},
    clearTimeout() {},
    setTimeout() {},
    setInterval(fn) { poll = fn; },
  };
  const fetch = async (path, options) => {
    const route = path.replace('/api/v1', '');
    const response = options.method
      ? writes[route]?.(options.body ? JSON.parse(options.body) : null)
      : responses[route];
    if (!response) throw Error('offline');
    return {ok: !response.error, status: response.error ? 409 : 200, json: async () => response};
  };

  vm.runInNewContext(readFileSync('src/naturepath/static/monitoring.js', 'utf8'), {window, document, fetch, AbortSignal});
  return {element, start: () => start(), poll: () => poll()};
}

const liveRoute = '/measurements?include=snapshot';
const analyticsRoute = '/analytics?limit=100';
const trailRoute = '/trail/points';
const healthRoute = '/system/health';

function sample(id) {
  const timestamp = new Date().toISOString();
  const local = {valid: true, quality: 'fresh', measured_at: timestamp, max_age_s: 30};
  const classification = {
    sample_id: id, state: 'caution', score: 2, valid_until: new Date(Date.now() + 30000).toISOString(),
    data_quality: {mandatory_valid: true},
    factors: {soil_moisture: {condition: 'DAMP', severity: 1}, inclination: {condition: 'HIGH', calibrated_tilt_deg: 8.1}},
  };
  return {
    sample_id: id, mode: 'simulation', timestamp,
    classification_status: {current: classification, stale: false},
    sensors: {moisture: {...local, values: {raw: 2048}}, button: {...local, values: {pressed: false}},
      environment: {...local, values: {humidity_pct: 55}}},
    environment: {sample_id: id, local_quality: 'invalid', weather_status: 'available', measurements: {
      temperature_c: {value: 0, unit: '°C', observed_at: timestamp, fresh: true, fallback: true},
      humidity_pct: {value: 55, unit: '%RH', observed_at: timestamp, fresh: true, fallback: false},
    }},
  };
}

test('live data stays paired and expired or absent data loses its current status', async () => {
  const current = sample('first');
  current.classification_status.current.sample_id = 'racing';
  current.environment.sample_id = 'racing';
  const data = {[liveRoute]: current, [healthRoute]: {status: 'degraded', services: {
    collector: {status: 'running', acquisition_status: 'unavailable'}, mqtt: {enabled: false},
  }}};
  const {element, start, poll} = harness(data);
  await start();
  assert.equal(element('classification-state').textContent, 'Unavailable');
  assert.equal(element('reading-moisture').textContent, '2,048 ADC');
  assert.equal(element('reading-temperature').textContent, 'Unavailable');
  assert.equal(element('trail-capture-btn').disabled, true);
  assert.equal(element('health-top-collector').textContent, 'Degraded');
  assert.equal(element('health-top-collector').dataset.tone, 'caution');
  assert.equal(element('health-top-mqtt').textContent, 'Disabled');

  data[liveRoute] = sample('paired');
  await poll();
  assert.equal(element('reading-moisture').textContent, 'Damp');
  assert.equal(element('reading-temperature').textContent, '0 °C');
  assert.equal(element('reading-temperature-detail').textContent, 'Open-Meteo estimate');
  assert.equal(element('live-temperature').textContent, '0 °C · Open-Meteo');
  assert.equal(element('weather-attribution').hidden, false);
  assert.equal(element('reading-button').textContent, 'Not pressed');
  assert.equal(element('monitoring-env-source').textContent, 'Local + Open-Meteo');

  data[liveRoute].classification_status.current.valid_until = '2020-01-01T10:00:00Z';
  data[liveRoute].sensors.moisture.stale_now = true;
  data[healthRoute].services.collector.acquisition_status = 'stale';
  await poll();
  assert.equal(element('monitoring-freshness').textContent, 'Stale');
  assert.equal(element('reading-moisture').textContent, 'Unavailable');
  assert.equal(element('reading-moisture-detail').textContent, 'Stale');
  assert.equal(element('health-top-collector').textContent, 'Stale');

  delete data[liveRoute];
  delete data[healthRoute];
  await poll();
  assert.equal(element('connection-indicator').textContent, 'API unavailable');
  assert.equal(element('reading-temperature').textContent, 'Unavailable');
  assert.equal(element('weather-attribution').hidden, true);
  assert.equal(element('health-top-collector').textContent, 'Unavailable');
});

test('recorded capture and reset follow the backend and preserve map selection and zoom', async () => {
  const data = {[liveRoute]: sample('sample-A'), [trailRoute]: {
    points: [{point_id: 'pA', distance_m: 0, capture: null}, {point_id: 'pB', distance_m: 150, capture: null}],
    summary: {recorded_count: 0, total_count: 2, score: null},
  }};
  let reject = true;
  const {element, start, poll} = harness(data, {
    '/trail/points/pB/capture': ({sample_id}) => {
      if (reject) return {error: {message: 'Sample expired.'}};
      assert.equal(sample_id, data[liveRoute].sample_id);
      data[trailRoute].points[1].capture = {classification: data[liveRoute].classification_status.current, sample: data[liveRoute]};
      data[trailRoute].summary.recorded_count = 1;
      return {};
    },
    '/trail/reset': () => {
      data[trailRoute].points[1].capture = null;
      data[trailRoute].summary.recorded_count = 0;
      return {};
    },
  });
  await start();
  const markers = element('trail-markers').children;
  markers[1].trigger();
  element('map-zoom-in').trigger();
  const zoom = element('trail-schematic').attributes.viewBox;
  await poll();
  assert.equal(element('selected-point-title').textContent, '02 · Point 2');
  assert.equal(element('trail-markers').children, markers);
  assert.equal(element('trail-schematic').attributes.viewBox, zoom);
  await element('trail-capture-btn').trigger();
  assert.equal(element('trail-recorded-count').textContent, '0 / 2');
  assert.match(element('trail-action-message').textContent, /expired/);
  reject = false;
  await element('trail-capture-btn').trigger();
  assert.equal(element('trail-recorded-count').textContent, '1 / 2');
  assert.equal(element('capture-label').textContent, 'Replace capture');
  assert.equal(element('trail-capture-btn').disabled, true);

  data[liveRoute] = sample('sample-B');
  await poll();
  await element('trail-capture-btn').trigger();
  assert.match(element('trail-action-message').textContent, /Replaced/);
  assert.equal(markers[1].dataset.tone, 'caution');
  element('trail-reset-btn').trigger();
  assert.equal(element('trail-reset-confirm').hidden, false);
  await element('trail-reset-confirm-btn').trigger();
  assert.equal(element('trail-recorded-count').textContent, '0 / 2');
  assert.equal(markers[1].dataset.tone, 'unknown');
});

test('freshness uses the snapshot clock when the browser clock differs', async () => {
  const station = sample('paired');
  station.snapshot_at = '2020-01-01T10:00:00Z';
  station.classification_status.current.valid_until = '2020-01-01T10:00:30Z';
  station.sensors.moisture.measured_at = station.snapshot_at;
  const {element, start} = harness({[liveRoute]: station});
  await start();
  assert.equal(element('monitoring-freshness').textContent, 'Fresh');
  assert.equal(element('reading-moisture').textContent, 'Damp');
});

test('all chart selectors render backend statistics and use effective thresholds', async () => {
  const statistics = {valid_count: 1, excluded_count: 1, mean: 22, max: 35};
  const data = {[analyticsRoute]: {
    series: [{ltci: 2}, {ltci: null}], cycle_count: 2, window_size: 100,
    metrics: Object.fromEntries(['soil_moisture_raw', 'calibrated_inclination', 'ambient_temperature', 'ambient_humidity']
      .map(key => [key, statistics])),
    surface_water: {...statistics, detected_percent: 0}, ltci: {...statistics, distribution: {good: 0, caution: 1, poor: 0}},
    thresholds: {soil_thresholds_raw: [1496, 2340.5], inclination_thresholds_deg: [4, 7, 10]},
  }};
  const {element, start} = harness(data);
  await start();
  const selectors = element('analytics-selector').children;
  assert.equal(element('analytics-content').children[0].children[1].textContent, '1 / 2');
  for (const [index, unit] of ['ADC', '%', '°', '°C', '%RH'].entries()) {
    selectors[index + 1].trigger();
    assert.match(element('analytics-content').children[2].children[1].textContent, new RegExp(unit));
    if (index === 0) assert.match(element('chart-legend').children[2].textContent, /1,496 ADC · 2,340\.5 ADC/);
  }
});
