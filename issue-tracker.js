(function (root) {
  "use strict";
  const STORAGE_KEY = "linen-audit-url-checklist-v1";
  const key = (id, url) => JSON.stringify([id, url]);
  const empty = () => ({ version: 1, items: {} });
  function valid(item) {
    try {
      const url = new URL(item.url);
      return typeof item.issue_id === "string" && /^[a-z0-9-]+$/.test(item.issue_id) &&
        url.protocol === "https:" && ["www.linenuniverse.net", "linenuniverse.net"].includes(url.hostname) && !url.username && !url.password;
    } catch { return false; }
  }
  function parseBackup(value) {
    const parsed = typeof value === "string" ? JSON.parse(value) : value;
    if (!parsed || parsed.version !== 1 || !parsed.items || Array.isArray(parsed.items) || typeof parsed.items !== "object") throw new Error("Choose a valid Linen audit checklist backup.");
    const state = empty();
    const entries = Object.values(parsed.items);
    if (entries.length > 50000) throw new Error("Checklist backup is too large.");
    for (const item of entries) {
      if (!valid(item)) throw new Error("Checklist contains an invalid issue or website URL.");
      state.items[key(item.issue_id, item.url)] = {
        issue_id: item.issue_id, url: item.url,
        title: String(item.title || item.issue_id), category: String(item.category || "Other"),
        severity: ["High", "Medium", "Low"].includes(item.severity) ? item.severity : "Low",
        status: ["pending", "ready", "revision", "solved", "unverified"].includes(item.status) ? item.status : "unverified",
        last_run: String(item.last_run || ""), last_run_at: String(item.last_run_at || ""),
        requested_run: item.requested_run ? String(item.requested_run) : null,
        requested_at: item.requested_at ? String(item.requested_at) : null,
      };
    }
    return state;
  }
  function read(storage) {
    try { const raw = storage?.getItem(STORAGE_KEY); return raw ? { state: parseBackup(raw) } : { state: empty() }; }
    catch { return { state: empty(), error: "Saved checklist could not be read. Import a backup to restore it." }; }
  }
  function write(state, storage) {
    try { if (!storage) throw new Error(); storage.setItem(STORAGE_KEY, JSON.stringify(state)); return null; }
    catch { return "Checkbox changes are only in memory: browser storage is unavailable. Export a backup before leaving."; }
  }
  function reconcile(summary, prior = empty()) {
    const audit = summary.audit;
    const next = empty();
    const groups = summary.tracking?.groups || Object.fromEntries(summary.issues.map(i => [i.id, i]));
    const records = summary.tracking?.items || summary.issues.flatMap(i => i.affected_urls.map(url => ({ issue_id: i.id, url, outcome: "failing", checked_at: audit.completed_at })));
    for (const record of records) {
      const id = key(record.issue_id, record.url);
      const old = prior.items[id];
      const group = groups[record.issue_id] || {};
      const item = { ...record, title: group.title || record.issue_id, category: group.category || "Other", severity: group.severity || "Low",
        last_run: audit.run_id, last_run_at: audit.completed_at, requested_run: null, requested_at: null };
      // A request cannot be verified by the same crawl, an older report, or a crawl already underway when it was ticked.
      const later = old && old.last_run !== audit.run_id && Date.parse(audit.completed_at) > Date.parse(old.last_run_at);
      const afterRequest = later && Date.parse(audit.started_at) >= Date.parse(old.requested_at);
      if (old?.requested_run && !afterRequest) {
        Object.assign(item, { status: "ready", requested_run: old.requested_run, requested_at: old.requested_at });
      } else if (record.outcome === "passed") item.status = "solved";
      else if (record.outcome === "unverified") item.status = "unverified";
      else item.status = old?.requested_run || old?.status === "revision" || old?.status === "solved" ? "revision" : "pending";
      next.items[id] = item;
    }
    for (const [id, old] of Object.entries(prior.items)) {
      if (!next.items[id]) next.items[id] = { ...old, status: "unverified", requested_run: null, requested_at: null,
        verification_reason: "This check is absent from the report. It has not been confirmed solved." };
    }
    return next;
  }
  function mark(state, id, checked, audit, now = new Date().toISOString()) {
    const item = state.items[id];
    if (!item || item.status === "solved") return state;
    return { version: 1, items: { ...state.items, [id]: { ...item,
      status: checked ? "ready" : item.outcome === "unverified" ? "unverified" : "pending",
      requested_run: checked ? audit.run_id : null, requested_at: checked ? now : null,
      last_run: audit.run_id, last_run_at: audit.completed_at } } };
  }
  function counts(state) {
    const result = { total: 0, pending: 0, ready: 0, revision: 0, solved: 0, unverified: 0 };
    for (const item of Object.values(state.items)) {
      result.total++; if (item.status !== "solved") result.pending++;
      if (item.status !== "pending") result[item.status]++;
    }
    return result;
  }
  const api = { STORAGE_KEY, key, empty, parseBackup, read, write, reconcile, mark, counts };
  root.LinenIssueTracker = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(globalThis);
