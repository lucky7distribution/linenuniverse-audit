const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const tracker = require('../issue-tracker.js');

class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.events = {}; this.value = ''; this.classList = { add() {}, remove() {} }; }
  appendChild(e) { this.children.push(e); return e; }
  replaceChildren(...items) { this.children = items; }
  insertRow() { return this.appendChild(new Element('tr')); }
  insertCell() { return this.appendChild(new Element('td')); }
  addEventListener(name, fn) { this.events[name] = fn; }
  setAttribute(name, value) { this[name] = value; }
}

test('dashboard renders the measured run, comparisons, filters and reload without duplicating rows', async () => {
  const root = path.resolve(__dirname, '..');
  const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
  const ids = new Map([...html.matchAll(/\bid="([^"]+)"/g)].map(m => [m[1], new Element('div')]));
  const summary = JSON.parse(fs.readFileSync(path.join(root, 'audit-data/dashboard-summary.json'), 'utf8'));
  const inventory = JSON.parse(fs.readFileSync(path.join(root, 'audit-data/url-inventory.json'), 'utf8'));
  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'audit-data/latest.json'), 'utf8'));
  const context = vm.createContext({
    document: { getElementById: id => ids.get(id), createElement: tag => new Element(tag), querySelectorAll: () => [] },
    Option: function(text, value) { this.textContent = text; this.value = value; },
    LinenAuditData: { load: async () => ({ summary, inventory, manifest }) },
    LinenIssueTracker: tracker,
    URL, Date, Intl, Blob, window: { setTimeout },
  });
  const inline = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).join('\n');
  vm.runInContext(inline, context);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ids.get('metric-description').textContent, summary.metrics.missing_meta_descriptions.toLocaleString('en-US'));
  assert.equal(ids.get('metric-broken').textContent, summary.metrics.broken_category_destinations.toLocaleString('en-US'));
  assert.equal(ids.get('metric-score').textContent, summary.score ? `${summary.score.value}/100` : 'Unscored');
  const scoreRowCount = summary.score ? summary.score.categories.reduce((n, c) => n + 1 + c.rules.length, 0) + summary.score.unscored.length : 0;
  assert.equal(ids.get('score-categories').children.length, scoreRowCount);
  assert.ok(ids.get('freshness-note').textContent.includes(summary.audit.run_id));
  const groupCount = summary.tracking ? new Set(summary.tracking.items.map(i => i.issue_id)).size : summary.issues.length;
  assert.equal(ids.get('issue-rows').children.length, groupCount);
  assert.equal(ids.get('download-summary').href, manifest.summary_url);
  assert.equal(ids.get('url-rows').children.length, inventory.length);
  function descendants(el) { return [el, ...el.children.flatMap(descendants)]; }
  const checks = descendants(ids.get('issue-rows')).filter(el => el.type === 'checkbox');
  const expectedChecks = summary.tracking ? summary.tracking.items.length : summary.issues.reduce((n, i) => n + i.affected_urls.length, 0);
  assert.equal(checks.length, expectedChecks, 'every issue URL has a checkbox, with no five-URL truncation');
  const target = checks.find(el => !el.disabled);
  target.checked = true; target.events.change();
  assert.equal(ids.get('check-ready').textContent, '1');
  await ids.get('reload-results').events.click();
  assert.equal(ids.get('check-ready').textContent, '1', 'same-run reload preserves request');
  ids.get('issue-progress').value = 'ready'; ids.get('issue-progress').events.change();
  assert.equal(descendants(ids.get('issue-rows')).filter(el => el.type === 'checkbox').length, 1);
  ids.get('issue-progress').value = ''; ids.get('issue-progress').events.change();
  ids.get('url-page-size').value = '50'; ids.get('url-page-size').events.change();
  assert.equal(ids.get('url-rows').children.length, Math.min(50, inventory.length));
  assert.equal(ids.get('comparison-rows').children.length, 6);
  ids.get('url-status').value = '404'; ids.get('url-status').events.change();
  const missingCount = inventory.filter(row => row.status === 404).length;
  assert.equal(ids.get('url-rows').children.length, Math.max(1, missingCount));
  if (!missingCount) assert.equal(ids.get('url-rows').children[0].children[0].textContent, 'No URLs match these filters.');
  const count = ids.get('seo-coverage').children.length;
  await ids.get('reload-results').events.click();
  assert.equal(ids.get('score-categories').children.length, scoreRowCount);
  assert.equal(ids.get('seo-coverage').children.length, count);
  assert.equal(ids.get('reload-results').disabled, false);
});
