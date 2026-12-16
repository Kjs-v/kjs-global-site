// Drafts of half-filled portal forms (shared/lib/drafts.ts): the safety cases. Blocked storage, broken drafts, a
// log out in another tab, and an old draft over a record someone changed since.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { load } from './_load.mjs';

const drafts = await load('shared/lib/drafts');
const HOUR = 3_600_000;
// A localStorage stand-in (Map)
function fakeStore() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => { m.set(k, String(v)); },
    removeItem: (k) => { m.delete(k); },
    key: (i) => [...m.keys()][i] ?? null,
    get length() { return m.size; },
    map: m,
  };
}

test('drafts safety: storage blocked by the browser gives no store, and log out / the sweep still work', () => {
  globalThis.window = { get localStorage() { throw new Error('SecurityError: access is denied'); } };
  try {
    assert.equal(drafts.draftStore(), null);
    assert.doesNotThrow(() => drafts.clearAllDrafts(drafts.draftStore()));
    assert.doesNotThrow(() => drafts.sweepOldDrafts(drafts.draftStore(), 8, 0));
  } finally {
    delete globalThis.window;
  }
  assert.equal(drafts.draftStore(), null); // on the server (no window): none either
  const s = fakeStore();
  globalThis.window = { localStorage: s };
  try {
    assert.equal(drafts.draftStore(), s); // allowed: the real one
  } finally {
    delete globalThis.window;
  }
});

test('drafts safety: an empty or broken draft is no draft, and never empties the form', () => {
  const s = fakeStore();
  for (const raw of [JSON.stringify({ at: 0 }), JSON.stringify({ at: 0, value: null }), 'not json', JSON.stringify({ value: { a: 1 } })]) {
    s.setItem('k', raw);
    assert.equal(drafts.readSaved(s, 'k', 8, HOUR), null, raw);
    assert.equal(s.getItem('k'), null, raw); // and it is removed
  }
  const start = { title: 'T', notes: '' };
  assert.deepEqual(drafts.restoredValue(start, null), start);
  assert.deepEqual(drafts.restoredValue(start, 'a string'), start); // another shape than the form: not used
  assert.deepEqual(drafts.restoredValue(start, ['x']), start);
  assert.deepEqual(drafts.restoredValue([1], { a: 1 }), [1]);
  assert.equal(drafts.restoredValue('', 5), '');
  assert.deepEqual(drafts.restoredValue(start, { notes: 'mine' }), { title: 'T', notes: 'mine' }); // allowed: the right shape
});

test('drafts safety: after a log out (in any tab), a tab opened before it keeps no more drafts', () => {
  const s = fakeStore();
  const key = drafts.draftKey(7, 'new-lead');
  drafts.writeDraft(s, key, { name: 'a' }, 50); // the portal's opening not known yet: kept
  assert.deepEqual(drafts.readDraft(s, key, 8, 60), { name: 'a' });
  drafts.startDrafts(100); // this tab's portal opened
  drafts.writeDraft(s, key, { name: 'b' }, 150);
  assert.deepEqual(drafts.readDraft(s, key, 8, 160), { name: 'b' });
  drafts.clearAllDrafts(s, 200); // Log out, here or in another tab of this browser
  assert.equal(s.getItem(key), null);
  drafts.writeDraft(s, key, { name: 'still typing in the other tab' }, 250);
  assert.equal(s.getItem(key), null); // not kept
  drafts.startDrafts(300); // logged in again: the portal opens again
  drafts.writeDraft(s, key, { name: 'c' }, 350);
  assert.deepEqual(drafts.readDraft(s, key, 8, 360), { name: 'c' });
});

test('drafts safety: an old edit draft puts back only what the person changed, never undoes a newer change', () => {
  const s = fakeStore();
  const key = drafts.draftKey(7, 'ticket-edit-5');
  const shownThen = { title: 'Printer broken', description: 'Floor 2' };
  drafts.writeDraft(s, key, { title: 'Printer broken', description: 'Floor 2, room 4' }, 0, shownThen);
  const saved = drafts.readSaved(s, key, 8, HOUR);

  // Nobody changed the ticket since: the draft comes back as typed
  assert.deepEqual(drafts.mergeDraft(shownThen, saved), { value: { title: 'Printer broken', description: 'Floor 2, room 4' }, changed: false });

  // Someone renamed it since: their title stays, my description comes back, and the form says so
  const now = { title: 'Printer broken (all floors)', description: 'Floor 2' };
  assert.deepEqual(drafts.mergeDraft(now, saved), { value: { title: 'Printer broken (all floors)', description: 'Floor 2, room 4' }, changed: true });

  // A draft kept before this change (no start in it): as before, the kept fields over the form
  assert.deepEqual(drafts.mergeDraft(now, { value: { description: 'x' } }), { value: { title: 'Printer broken (all floors)', description: 'x' }, changed: false });

  // Secrets stay out of the kept start too
  drafts.writeDraft(s, 'p', { name: 'n' }, 0, { name: '', password: 'secret' });
  assert.equal(JSON.parse(s.getItem('p')).start.password, undefined);
});

test('drafts safety: a Date, Map or Set is kept as it is, never emptied to {}', () => {
  const when = new Date('2026-12-15T10:00:00Z');
  const kept = drafts.keepable({ when, tags: new Set(['a']), note: 'x', inner: { pin: '1', ok: 1 } });
  assert.equal(kept.when, when);
  assert.ok(kept.tags instanceof Set);
  assert.deepEqual(kept.inner, { ok: 1 }); // a plain object is still searched for secrets
});

test('drafts safety: a slow "who am I" asked before a log out in another tab never switches drafts back on', () => {
  const s = fakeStore();
  const key = drafts.draftKey(7, 'report-problem');
  drafts.startDrafts(100);
  // Asked at 150, log out in another tab at 200, the answer comes at 250: the portal starts drafts from when it ASKED
  drafts.clearAllDrafts(s, 200);
  drafts.startDrafts(150);
  drafts.writeDraft(s, key, { text: 'still typing' }, 260);
  assert.equal(s.getItem(key), null); // not kept
  drafts.startDrafts(300); // a question asked after the log out (logged in again): kept again
  drafts.writeDraft(s, key, { text: 'new' }, 310);
  assert.deepEqual(drafts.readDraft(s, key, 8, 320), { text: 'new' });
});

test('drafts safety: the portal frame starts drafts from the question, and starts afresh for another person', () => {
  const shell = readFileSync(fileURLToPath(new URL('../src/shells/portal/PortalShell.tsx', import.meta.url)), 'utf8');
  assert.match(shell, /startDrafts\(sentAt\)/); // not Date.now(): a slow answer must not switch drafts back on
  assert.doesNotMatch(shell, /startDrafts\(Date\.now\(\)\)/);
  assert.match(shell, /<ToastProvider key=\{me\.id\}>/); // another person's id: the page and its forms start again
});

test('drafts safety: every way out of the portal (Log out, a session that ran out) forgets the drafts', async () => {
  const calls = [];
  const out = await load('shared/lib/signed-out', `
    function forgetAccount() { globalThis.__calls.push('account'); }
    function draftStore() { return 'store'; }
    function clearAllDrafts(s) { globalThis.__calls.push('drafts:' + s); }`);
  globalThis.__calls = calls;
  out.forgetLoggedOutPerson();
  assert.deepEqual(calls, ['account', 'drafts:store']);
  delete globalThis.__calls;
});

test('drafts safety: a late check from a form that is gone is dropped (useFormDraft)', () => {
  // No React test setup: the rule is checked in the source. A reset's check runs a moment later; by then the form may
  // be another record's, and the old fields would be kept as its draft (a saved product edit coming back).
  const hook = readFileSync(fileURLToPath(new URL('../src/shared/lib/useFormDraft.ts', import.meta.url)), 'utf8');
  // Either guard: a `live` flag, or the waiting timer cancelled when the form goes
  const flag = /if \(live\) check\(\)/.test(hook) && /live = false;/.test(hook);
  const cancelled = /timer = window\.setTimeout/.test(hook) && /window\.clearTimeout\(timer\)/.test(hook);
  assert.ok(flag || cancelled);
});

test('drafts safety: a saved product edit is not undone by its draft, and each user gets a fresh edit form', () => {
  const src = (p) => readFileSync(fileURLToPath(new URL(`../src/app/[locale]/(admin)/admin/${p}`, import.meta.url)), 'utf8');
  const products = src('products/page.tsx');
  // After an edit is saved, no form.reset() just before load(): it put the old values back as the product's draft
  assert.doesNotMatch(products, /form\.reset\(\);\s*load\(\);\s*\} catch/);
  assert.match(src('users/[id]/page.tsx'), /<UserForm key=\{user\.id\}/);
});
