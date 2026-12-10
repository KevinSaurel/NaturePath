// Exercise the shipped polling/render path with Node's built-in test runner.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {test} = require('node:test');
const vm = require('node:vm');

test('partial API responses preserve provenance, expiry, quality and unavailable metrics', async () => {
  class Element {
    children = [];
    append(...items) { this.children.push(...items); }
    replaceChildren(...items) { this.children = items; }
    querySelector() { return this.detail ||= new Element(); }
    newChild() { const child = new Element(); this.append(child); return child; }
    createTHead() { return this.newChild(); }
    createTBody() { return this.newChild(); }
    insertRow() { return this.newChild(); }
    getBoundingClientRect() { return {width: 700}; }
    getContext() { return new Proxy({}, {get: () => () => {}}); }
    set innerHTML(_) { throw Error('API rendering must use text nodes'); }
  }
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, new Element());
    return elements.get(id);
  };
  let start, poll;
  const document = {getElementById: element, createElement: () => new Element(),
    addEventListener: (_, fn) => { start = fn; }};
  const window = {addEventListener() {}, clearTimeout() {}, setInterval(fn) { poll = fn; }};
  const observed = '2020-01-01T10:00:00Z';
  const reading = {quality: 'stale', valid: false, error: 'expired ADC', measured_at: observed};
  const field = {value: 0, unit: '°C', observed_at: observed, fresh: true, fallback: true};
  const data = {
    status: {current: {state: 'poor', score: 4, valid_until: observed}},
    measurements: {sensors: {moisture: reading}},
    'history?limit=100': {cycles: [{sample: {timestamp: observed, sensors: {moisture: reading}}}]},
    environment: {local_quality: 'invalid', weather_status: 'available', measurements: {
      temperature_c: field, humidity_pct: {...field, value: 55, unit: '%RH', fallback: false},
    }},
    'system/health': {status: 'degraded', metrics: {cpu_temperature: {available: true, celsius: null},
      cpu_load: {available: false, cpu_percent: null, load_1m: 1, load_5m: 2, load_15m: 3}}},
    'analytics?limit=100': {window_status: 'partial', cycle_count: 1, window_size: 100,
      items: [{label: '<sensor>', available: false, unit: '<unit>', valid_count: 0, total_cycles: 1}]},
  };
  const fetch = async path => {
    const value = data[path.slice('/api/v1/'.length)];
    if (!value) throw Error('offline');
    return {ok: true, json: async () => value};
  };
  vm.runInNewContext(readFileSync('src/naturepath/static/monitoring.js', 'utf8'), {window, document, fetch});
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
  assert.match(element('history-issues').children[0].textContent, /stale.*expired ADC/);
  assert.equal(element('readings-grid').children[0].children.at(-1).textContent, 'expired ADC');
  const body = element('analytics-content').children[0].children[1];
  assert.equal(body.children[0].children[0].textContent, '<sensor>');
  assert.equal(element('connection-indicator').textContent, 'API ONLINE');
  delete data.environment;
  await poll();
  assert.equal(element('connection-indicator').textContent, 'API DEGRADED');
  assert.match(element('environment-temperature').textContent, /Unavailable/);
  for (const key of Object.keys(data)) delete data[key];
  await poll();
  assert.equal(element('connection-indicator').textContent, 'API OFFLINE');
});
