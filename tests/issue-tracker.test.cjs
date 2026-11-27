const { test } = require('node:test');
const assert = require('node:assert/strict');
const T = require('../issue-tracker.js');
const url = 'https://www.linenuniverse.net/shop/example-1';
const id = T.key('missing-meta-descriptions', url);
function report(run, outcome = 'failing') {
  return { audit: { run_id: String(run), started_at: `2026-11-27T${run}:00:00Z`, completed_at: `2026-11-27T${run}:10:00Z` }, issues: [],
    tracking: { groups: { 'missing-meta-descriptions': { title: 'Missing descriptions' } }, items: [{ issue_id: 'missing-meta-descriptions', url, outcome }] } };
}
test('checkbox is a recheck request, never an immediate solution; same-run reload retains it', () => {
  let state = T.reconcile(report('10'));
  state = T.mark(state, id, true, report('10').audit, '2026-11-27T10:20:00Z');
  assert.equal(state.items[id].status, 'ready');
  state = T.reconcile(report('10'), T.parseBackup(JSON.stringify(state)));
  assert.equal(state.items[id].status, 'ready');
  assert.equal(T.counts(state).pending, 1);
});
test('next fresh failed audit unchecks and requests revision; passing audit turns green', () => {
  const marked = T.mark(T.reconcile(report('10')), id, true, report('10').audit, '2026-11-27T10:20:00Z');
  let state = T.reconcile(report('11'), marked);
  assert.equal(state.items[id].status, 'revision'); assert.equal(state.items[id].requested_run, null);
  assert.equal(T.reconcile(report('11'), state).items[id].status, 'revision');
  state = T.reconcile(report('12', 'passed'), state);
  assert.equal(state.items[id].status, 'solved'); assert.equal(T.counts(state).pending, 0);
  assert.equal(T.reconcile(report('13'), state).items[id].status, 'revision');
});
test('audit already in flight when checkbox was ticked cannot verify the request', () => {
  const marked = T.mark(T.reconcile(report('10')), id, true, report('10').audit, '2026-11-27T11:05:00Z');
  assert.equal(T.reconcile(report('11', 'passed'), marked).items[id].status, 'ready');
});
test('not crawled or unavailable checks cannot turn green, including edited/imported statuses', () => {
  const state = T.reconcile(report('10', 'passed'));
  assert.equal(T.reconcile(report('11', 'unverified'), state).items[id].status, 'unverified');
  const absent = report('12'); absent.tracking.items = [];
  assert.equal(T.reconcile(absent, state).items[id].status, 'unverified');
  assert.equal(T.reconcile(report('11'), T.parseBackup(JSON.stringify(state))).items[id].status, 'revision');
});
test('storage roundtrip, failures, duplicate keys and unsafe import are handled', () => {
  const values = new Map(); const storage = { setItem: (k,v) => values.set(k,v), getItem: k => values.get(k) };
  const state = T.reconcile(report('10'));
  assert.equal(T.write(state, storage), null); assert.equal(Object.keys(T.read(storage).state.items).length, 1);
  assert.match(T.write(state, null), /Export/);
  assert.throws(() => T.parseBackup({ version: 1, items: { a: { issue_id: 'bad', url: 'javascript:alert(1)' } } }), /invalid/);
  storage.setItem(T.STORAGE_KEY, '{bad'); assert.ok(T.read(storage).error);
});
