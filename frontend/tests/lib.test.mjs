// Unit tests for small helpers (the .ts files under src/shared, src/shells and src/features), with Node's
// built-in test runner (no extra package):
//   npm test        (from frontend/)
// Each TypeScript file is compiled on the fly with the project's own TypeScript, then imported.
// A helper is found by its file name wherever it lives under src/, so moving it to another folder needs no change here.
// SRC_DIR=<folder> runs the same tests on another copy of src/ (e.g. old code, to see them fail).
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';
import ts from 'typescript';

const SRC = process.env.SRC_DIR || fileURLToPath(new URL('../src/', import.meta.url));

// Finds a helper under src/. `file` is a path ('shared/lib/api.ts') or just a file name ('safe-url.ts'). A bare name must
// match exactly one file; when two share a name (every feature has its own api.ts), the test gives the path.
const FOUND = readdirSync(SRC, { recursive: true }).map((p) => String(p).split('\\').join('/')).filter((p) => !p.includes('node_modules'));
function srcFile(file) {
  const byName = () => FOUND.filter((p) => p.split('/').pop() === file.split('/').pop());
  // A path that isn't there (SRC_DIR = an older src/ with the old folders): fall back to the file name
  const hits = file.includes('/') && FOUND.includes(file) ? [file] : byName();
  if (hits.length !== 1) throw new Error(`${file}: expected one file under src/, found ${hits.length}${hits.length ? ` (${hits.join(', ')}): give the path` : ''}`);
  return join(SRC, hits[0]);
}
const OUT = mkdtempSync(join(tmpdir(), 'kjs-lib-test-'));
process.on('exit', () => rmSync(OUT, { recursive: true, force: true }));
const ORIGIN = 'http://localhost:3002';

/** Compiles src/.../<name>.ts (with its imports replaced by `stubs`) and returns the compiled file's URL. */
function compile(name, stubs = '', before = '') {
  // Every import (one line or several) is removed; `stubs` (added after) and `before` (added first, for what
  // the file uses as soon as it loads) define what the file needs instead
  const source = before + '\n' + readFileSync(srcFile(`${name}.ts`), 'utf8').replace(/^import\b[\s\S]*?from\s*['"][^'"]+['"];?/gm, '') + '\n' + stubs;
  const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
  // The file name carries a hash of the code: Node keeps every imported file for the whole run, so the same name
  // loaded again with other stubs must be a new file, or it silently gets the first load's stubs
  const hash = createHash('sha256').update(js).digest('hex').slice(0, 12);
  const file = join(OUT, `${name.replaceAll("/", "__")}.${hash}.mjs`);
  writeFileSync(file, js);
  return pathToFileURL(file).href;
}

/** Compiles src/.../<name>.ts (with its imports replaced by `stubs`) and imports it. */
async function load(name, stubs = '', before = '') {
  return import(compile(name, stubs, before));
}

// ---------- the loader itself ----------
test('load: the same file with other stubs is a new module (never the first load cached)', async () => {
  const one = await load('safe-url', 'export const __stub = 1;');
  const two = await load('safe-url', 'export const __stub = 2;');
  const again = await load('safe-url', 'export const __stub = 1;');
  assert.equal(one.__stub, 1);
  assert.equal(two.__stub, 2);
  assert.equal(again, one); // same code = same file = the same module
});

// ---------- safeNext: where to go after login ----------
globalThis.window = { location: { origin: ORIGIN } };
const { safeNext, withFrom, profileHref } = await load('safe-url');

test('safeNext keeps a normal page on our site', () => {
  assert.equal(safeNext('/admin/leads?status=new#top'), '/admin/leads?status=new#top');
  assert.equal(safeNext('/employee/tasks'), '/employee/tasks');
});

test('safeNext refuses other websites (open redirect)', () => {
  for (const evil of ['https://evil.com', '//evil.com', '/\\evil.com', 'evil.com', 'javascript:alert(1)']) {
    assert.equal(safeNext(evil), null, evil);
  }
});

test('safeNext refuses paths that become "//evil.com" once cleaned up (PR #12 review)', () => {
  for (const evil of ['/..//evil.com', '/.//evil.com', '/%2e%2e//evil.com', '/a/..//evil.com']) {
    assert.equal(safeNext(evil), null, evil);
  }
});

test('safeNext never leads back to the login page (repeated slashes, encoded letters too)', () => {
  for (const login of ['/employee/login', '/employee/login/', '/en/employee/login', '/employee//login', '//employee/login', '/employee/%6Cogin', '/employee/logi%6E']) {
    assert.equal(safeNext(login), null, login);
  }
});

// ---------- ?from= : the × back to the page you came from (shells/portal/CloseFrom.tsx) ----------
const fromOf = (link) => new URL(link, ORIGIN).searchParams.get('from');

test('withFrom: adds ?from= or &from=, and the page you came from comes back whole', () => {
  assert.equal(withFrom('/admin/approvals', '/employee/dashboard'), '/admin/approvals?from=%2Femployee%2Fdashboard');
  const link = withFrom('/admin/monitoring?tab=person&person=12', '/admin/dashboard?open=staff');
  assert.match(link, /^\/admin\/monitoring\?tab=person&person=12&from=/);
  const at = new URL(link, ORIGIN).searchParams;
  assert.equal(at.get('person'), '12'); // the page's own values are untouched
  assert.equal(at.get('tab'), 'person');
  assert.equal(fromOf(link), '/admin/dashboard?open=staff'); // "&" and "=" inside from don't leak into the page
  assert.equal(safeNext(fromOf(link)), '/admin/dashboard?open=staff');
  // Odd page names survive the round trip
  for (const f of ['/admin/x?a=1&b=2#top', '/employee/tasks?q=a b', '/admin/leads?q=%25&r=?', '/employee/me?n=ह', '/admin/d?e=😀'])
    assert.equal(fromOf(withFrom('/admin/approvals', f)), f, f);
});

test('withFrom: a #part stays at the end, so from= is still read', () => {
  const link = withFrom('/admin/leads#top', '/admin/dashboard');
  assert.equal(link, '/admin/leads?from=%2Fadmin%2Fdashboard#top');
  assert.equal(fromOf(link), '/admin/dashboard');
  assert.equal(new URL(link, ORIGIN).hash, '#top');
  assert.equal(fromOf(withFrom('/admin/leads?a=1#x', '/b')), '/b');
  assert.equal(fromOf(withFrom('/admin/leads#', '/b')), '/b');
  // A from= that itself has a #part comes back whole
  assert.equal(fromOf(withFrom('/admin/approvals', '/admin/users#row-5')), '/admin/users#row-5');
});

test('profileHref: Profile opens with a way back to the page you were on; on Profile itself, plain', () => {
  assert.equal(fromOf(profileHref('/admin/leads')), '/admin/leads');
  assert.equal(new URL(profileHref('/admin/leads'), ORIGIN).pathname, '/employee/me');
  assert.equal(profileHref('/employee/me'), '/employee/me');
  assert.equal(profileHref('/en/employee/me'), '/en/employee/me');
  assert.equal(profileHref('/employee/me/x'), '/employee/me/x');
  // Already on Profile: its own way back is kept
  assert.equal(profileHref('/employee/me?from=%2Fadmin%2Fleads'), '/employee/me?from=%2Fadmin%2Fleads');
  // The page's ?query comes back whole (an open panel, a tab, a filter)
  for (const at of ['/employee/dashboard?open=activity', '/admin/monitoring?tab=person&person=12', '/admin/leads?status=new#top'])
    assert.equal(fromOf(profileHref(at)), at, at);
  assert.equal(fromOf(profileHref('/employee/messages')), '/employee/messages'); // not mistaken for /employee/me
  assert.equal(fromOf(profileHref('/employee/meetings')), '/employee/meetings');
});

test('the × never leaves the site: a from= that is not our own page goes to the start page', () => {
  for (const evil of ['https://evil.com', '//evil.com', '/\\evil.com', 'javascript:alert(1)', '/..//evil.com',
    '/%2e%2e//evil.com', 'evil.com', '', ' ', '/employee/login', 'data:text/html,x', '\t//evil.com', '/\n/evil.com'])
    assert.equal(safeNext(fromOf(withFrom('/admin/approvals', evil))), null, JSON.stringify(evil));
  // A from= typed by hand (not made by withFrom) is checked the same way
  assert.equal(safeNext(new URL('/admin/approvals?from=//evil.com', ORIGIN).searchParams.get('from')), null);
});

// ---------- Whose day a viewer may open (shared/lib/can.ts canSeeDay = the server's monitoring rule) ----------
const { canSeeDay } = await load('can');

test('canSeeDay: full access sees everyone; others only the people who report to them; always needs monitoring.view', () => {
  const admin = { id: 1, role: 'admin', permissions: ['monitoring.view'] };
  const manager = { id: 2, role: 'staff', permissions: ['monitoring.view', 'staff.approve'] };
  assert.equal(canSeeDay(admin, { id: 9, reporting_to: 5 }), true);
  assert.equal(canSeeDay(admin, { id: 9 }), true);
  assert.equal(canSeeDay(manager, { id: 9, reporting_to: 2 }), true);
  assert.equal(canSeeDay(manager, { id: 9, reporting_to: 5 }), false); // another team
  assert.equal(canSeeDay(manager, { id: 9, reporting_to: null }), false);
  assert.equal(canSeeDay(manager, { id: 9 }), false); // an older server without reporting_to
  assert.equal(canSeeDay(manager, { id: 2, reporting_to: null }), false); // not even yourself (the server says no too)
  // No monitoring.view: nobody, not even with full access (the One employee tab needs it)
  assert.equal(canSeeDay({ id: 1, role: 'admin', permissions: ['monitoring.approve'] }, { id: 9 }), false);
  assert.equal(canSeeDay({ id: 2, role: 'staff', permissions: [] }, { id: 9, reporting_to: 2 }), false);
  assert.equal(canSeeDay({ id: 2, role: 'staff', permissions: null }, { id: 9, reporting_to: 2 }), false);
  // A string id from somewhere is not the same person
  assert.equal(canSeeDay(manager, { id: 9, reporting_to: '2' }), false);
});

// ---------- A staff name that opens their day (can.ts mayOpenDay: dashboard Staff list + Manage employees) ----------
// can.ts uses the real canSee: compile modules.ts and import canSee from that file
const { mayOpenDay } = await load('shared/lib/can', `import { canSee } from ${JSON.stringify(compile('modules'))};`);
const { personLink: dayLink } = await load('person');

test('mayOpenDay: canSeeDay, the Monitoring area on, and an account that has days', () => {
  const admin = { id: 1, role: 'admin', permissions: ['monitoring.view'], modules: {} };
  const manager = { id: 2, role: 'staff', permissions: ['monitoring.view'], modules: { monitoring: true } };
  assert.equal(mayOpenDay(admin, { id: 9, status: 'active' }), true);
  assert.equal(mayOpenDay(admin, { id: 9, status: 'disabled' }), true); // a disabled account still has its past days
  assert.equal(mayOpenDay(admin, { id: 9 }), true); // no status sent: not a sign-up
  assert.equal(mayOpenDay(admin, { id: 1, status: 'active' }), true); // your own day, as on the dashboard
  assert.equal(mayOpenDay(manager, { id: 9, reporting_to: 2, status: 'active' }), true);
});

test('mayOpenDay: no link for another team, without monitoring.view, with Monitoring off, or for a sign-up', () => {
  const admin = { id: 1, role: 'admin', permissions: ['monitoring.view'], modules: {} };
  const manager = { id: 2, role: 'staff', permissions: ['monitoring.view'], modules: {} };
  assert.equal(mayOpenDay(manager, { id: 9, reporting_to: 5, status: 'active' }), false); // another team
  assert.equal(mayOpenDay(manager, { id: 9, reporting_to: null, status: 'active' }), false);
  assert.equal(mayOpenDay({ ...admin, permissions: [] }, { id: 9, status: 'active' }), false); // no monitoring.view
  assert.equal(mayOpenDay({ ...admin, modules: { monitoring: false } }, { id: 9, status: 'active' }), false); // area off
  assert.equal(mayOpenDay(admin, { id: 9, status: 'pending' }), false); // a sign-up has no days yet
  assert.equal(mayOpenDay(admin, { id: 9, status: 'rejected' }), false);
  assert.equal(mayOpenDay({ ...admin, permissions: null }, { id: 9, status: 'active' }), false); // odd answer: no link
});

test('the day link from Manage employees has no ?from= (so no ×); the dashboard adds one', () => {
  assert.equal(dayLink(9), '/admin/monitoring?tab=person&person=9');
  assert.equal(fromOf(dayLink(9)), null);
  assert.equal(fromOf(withFrom(dayLink(9), '/admin/dashboard?open=staff')), '/admin/dashboard?open=staff');
});

// ---------- The list kept in the address (shared/lib/address.ts: Manage employees ?tab=; any text value) ----------
const { paramFrom, withParams } = await load('address');
const USERS_TABS = ['active', 'rejected', 'pending', 'disabled', 'all'];

test('paramFrom: a known tab is read; anything else is ignored', () => {
  assert.equal(paramFrom('?tab=disabled', 'tab', USERS_TABS), 'disabled');
  assert.equal(paramFrom('?tab=all&q=dev', 'tab', USERS_TABS), 'all');
  for (const bad of ['?tab=Disabled', '?tab=admin', '?tab=', '?tab=disabled%00', '?tab=<script>', '', '?']) {
    assert.equal(paramFrom(bad, 'tab', USERS_TABS), '', JSON.stringify(bad));
  }
  assert.equal(paramFrom('?tab=pending&tab=disabled', 'tab', USERS_TABS), 'pending'); // twice: the first one
});

test('paramFrom: a text value comes back as written (spaces, Hindi, symbols); missing is empty', () => {
  assert.equal(paramFrom('?q=dev+patel', 'q'), 'dev patel');
  assert.equal(paramFrom(`?q=${encodeURIComponent('देव & co?')}`, 'q'), 'देव & co?');
  assert.equal(paramFrom('?tab=all', 'q'), '');
});

test('withParams: sets and removes keys, keeps the others, the locale path and the #part', () => {
  const base = 'http://localhost:3002/en/admin/users';
  assert.equal(withParams(base, { tab: 'disabled', q: '' }), `${base}?tab=disabled`);
  assert.equal(withParams(`${base}?tab=disabled&q=dev`, { tab: '', q: '' }), base); // back to Accepted, no search
  assert.equal(withParams(`${base}?keep=1#top`, { tab: 'all', q: 'a&b=c' }), `${base}?keep=1&tab=all&q=a%26b%3Dc#top`);
  // What it writes reads back the same (round trip), even for odd text
  for (const q of ['dev patel', 'देव', '100%', 'a+b', '?&#=']) {
    assert.equal(paramFrom(new URL(withParams(base, { q })).search, 'q'), q, q);
  }
});

// ---------- A link to the page that is already open (address.ts isLinkToPage: Manage employees clears its search) ----------
const { isLinkToPage } = await load('address');
const SITE = 'https://twins.kjsindia.com';
/** A click like the browser's: on an element inside <a href=...> (attrs: target, download). */
function clickOn(href, { attrs = {}, ...keys } = {}) {
  const a = href === null ? null : {
    getAttribute: (n) => (n === 'href' ? href : attrs[n] ?? null),
    hasAttribute: (n) => n in attrs,
  };
  return { button: 0, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, ...keys, target: { closest: () => a } };
}

test('isLinkToPage: a plain click on a link to the open page counts (sidebar, tab, with ?query or language)', () => {
  for (const href of ['/admin/users', '/admin/users?tab=disabled', '/admin/users/', '/en/admin/users', `${SITE}/admin/users`, '/admin/users#top']) {
    assert.equal(isLinkToPage(clickOn(href), '/admin/users', SITE), true, href);
  }
  assert.equal(isLinkToPage(clickOn('/admin/users', { attrs: { target: '_self' } }), '/admin/users', SITE), true);
});

test('isLinkToPage: other pages, new tabs, downloads and non-links do not count', () => {
  for (const href of ['/admin/users/new', '/admin/users/5', '/admin/monitoring?tab=person&person=9', '/admin/usersx', '/', 'https://evil.com/admin/users', 'javascript:alert(1)']) {
    assert.equal(isLinkToPage(clickOn(href), '/admin/users', SITE), false, href);
  }
  for (const keys of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }, { button: 2 }]) {
    assert.equal(isLinkToPage(clickOn('/admin/users', keys), '/admin/users', SITE), false, JSON.stringify(keys));
  }
  assert.equal(isLinkToPage(clickOn('/admin/users', { attrs: { target: '_blank' } }), '/admin/users', SITE), false);
  assert.equal(isLinkToPage(clickOn('/admin/users', { attrs: { download: '' } }), '/admin/users', SITE), false);
  assert.equal(isLinkToPage(clickOn(null), '/admin/users', SITE), false); // not on a link (a button, the table)
  assert.equal(isLinkToPage({ button: 0, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, target: null }, '/admin/users', SITE), false);
  assert.equal(isLinkToPage(clickOn('http://[bad'), '/admin/users', SITE), false); // a broken address: no crash
});

// ---------- breaks ----------
const { canStartBreak, breakClock } = await load('breaks');

test('break: only a clear yes from the server shows the Break button', () => {
  assert.equal(canStartBreak({ modules: { breaks: true } }), true);
  assert.equal(canStartBreak({ modules: { breaks: false } }), false);
  assert.equal(canStartBreak({ modules: {} }), false); // an older server: the button would save nothing
  assert.equal(canStartBreak({}), false);
});

test('break clock: minutes, hours, a slow computer clock, a bad date', () => {
  const t = '2026-12-01T07:30:00+00:00';
  const at = Date.parse(t);
  assert.equal(breakClock(t, at), '0:00');
  assert.equal(breakClock(t, at + 307_000), '5:07');
  assert.equal(breakClock(t, at + 3_907_000), '1:05:07');
  assert.equal(breakClock(t, at - 60_000), '0:00');
  assert.equal(breakClock('nonsense', at), '0:00');
});

// ---------- api(): every answer is either the data or an ApiFailure ----------
// cache() (React) is used at the top of api.ts, so its stub goes first; here it just returns the function
const { api, upload, ApiFailure, READ_TIMEOUT_MS, SAVE_TIMEOUT_MS, moduleOffCalls } = await load('shared/lib/api', "const newRequestId = () => 'test-request-id'; const log = () => {}; let offs = 0; const moduleOff = () => { offs++; }; export const moduleOffCalls = () => offs;", 'const cache = (fn) => fn;');
const answer = (body, status = 200, type = 'application/json') => async () => new Response(body, { status, headers: { 'content-type': type } });

test('api returns readable JSON data', async () => {
  globalThis.fetch = answer('{"id":7,"name":"Asha"}');
  assert.deepEqual(await api('/auth/me'), { id: 7, name: 'Asha' });
});

test('api: a 204 (no content) is fine', async () => {
  globalThis.fetch = async () => new Response(null, { status: 204 });
  assert.equal(await api('/auth/logout', { method: 'POST' }), undefined);
});

test('api: a "success" (200) we cannot read is an error, never {} (PR #12 review)', async () => {
  globalThis.fetch = answer('<html>proxy page</html>', 200, 'text/html');
  await assert.rejects(api('/auth/me'), (err) => err instanceof ApiFailure && err.status === 200 && err.body.code === 'bad_response' && err.body.request_id === 'test-request-id');
});

test('upload: a "success" we cannot read is an error too (same rules as api)', async () => {
  globalThis.fetch = answer('<html>proxy page</html>', 200, 'text/html');
  await assert.rejects(upload('/files', new FormData()), (err) => err instanceof ApiFailure && err.body.code === 'bad_response');
  globalThis.fetch = answer('Bad gateway', 502, 'text/html');
  await assert.rejects(upload('/files', new FormData()), (err) => err.status === 502 && err.body.request_id === 'test-request-id');
});

test('api: a connection cut while a 200 is read is an error', async () => {
  const cut = new ReadableStream({ start(c) { c.enqueue(new TextEncoder().encode('{"id":')); c.error(new TypeError('network')); } });
  globalThis.fetch = async () => new Response(cut, { status: 200, headers: { 'content-type': 'application/json' } });
  await assert.rejects(api('/auth/me'), (err) => err instanceof ApiFailure && err.body.code === 'bad_response');
});

test('api: an error page that is not JSON keeps its status, with the request id', async () => {
  globalThis.fetch = answer('Bad gateway', 502, 'text/html');
  await assert.rejects(api('/auth/me'), (err) => err instanceof ApiFailure && err.status === 502 && err.body.request_id === 'test-request-id');
});

test('api: a JSON error keeps the server message and request id', async () => {
  globalThis.fetch = answer('{"code":"forbidden","message":"Not allowed.","details":{},"request_id":"srv-1"}', 403);
  await assert.rejects(api('/x'), (err) => err.status === 403 && err.message === 'Not allowed.' && err.body.request_id === 'srv-1');
});

test('api: a server that never answers ends as a time-out (timeoutMs)', async () => {
  globalThis.fetch = (_url, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason)));
  // AbortSignal.timeout's timer doesn't keep Node running (a page in a browser does): with nothing else to
  // do, Node would stop before it fires and cancel this test (seen in CI on Node 22). Keep Node running.
  const keepAlive = setTimeout(() => {}, 5_000);
  try {
    await assert.rejects(api('/auth/me', { timeoutMs: 50 }), (err) => err instanceof ApiFailure && err.status === 0 && err.body.code === 'timeout');
  } finally {
    clearTimeout(keepAlive);
  }
});

test('api: reads wait 20 s, saves 90 s (longer than nginx), upload has no limit (R40, PR #41 review)', async () => {
  assert.equal(READ_TIMEOUT_MS, 20_000);
  assert.equal(SAVE_TIMEOUT_MS, 90_000);
  const real = AbortSignal.timeout;
  let limit, seen;
  AbortSignal.timeout = (ms) => { limit = ms; return real.call(AbortSignal, ms); };
  globalThis.fetch = async (_url, init) => { seen = init.signal; return new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } }); };
  try {
    await api('/tasks');
    assert.equal(limit, 20_000, 'a read');
    await api('/tasks', { method: 'POST', body: {} });
    assert.equal(limit, 90_000, 'a save');
    await api('/boards/preview', { method: 'POST', body: {}, safeToRepeat: true });
    assert.equal(limit, 20_000, 'a POST that only reads');
    await api('/auth/login', { method: 'POST', body: {}, timeoutMs: 7, safeToRepeat: true });
    assert.equal(limit, 7, 'its own limit wins');
    seen = 'none';
    await upload('/files', new FormData());
    assert.equal(seen, undefined, 'upload() has no time limit: a big file on a slow line may take long');
  } finally {
    AbortSignal.timeout = real;
  }
});

test('api: a save with no clear answer is "unconfirmed" (may have been saved), never a plain failure', async () => {
  const unconfirmed = (err) => err instanceof ApiFailure && err.status === 0 && err.body.code === 'unconfirmed' && /may have been saved/.test(err.message);
  globalThis.fetch = answer('Gateway timeout', 504, 'text/html'); // nginx gave up, FastAPI may still finish
  await assert.rejects(api('/users', { method: 'POST', body: {} }), unconfirmed);
  globalThis.fetch = answer('Bad gateway', 502, 'text/html');
  await assert.rejects(api('/users', { method: 'POST', body: {} }), unconfirmed);
  globalThis.fetch = async () => { throw new TypeError('Failed to fetch'); }; // network cut
  await assert.rejects(api('/attendance/check-in', { method: 'POST' }), unconfirmed);
  globalThis.fetch = answer('<html>proxy page</html>', 200, 'text/html'); // "OK" we can't read
  await assert.rejects(api('/users', { method: 'POST', body: {} }), unconfirmed);
  // A time-out on a save
  globalThis.fetch = (_url, init) => new Promise((_resolve, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason)));
  const keepAlive = setTimeout(() => {}, 5_000);
  try {
    await assert.rejects(api('/users', { method: 'POST', body: {}, timeoutMs: 50 }), unconfirmed);
  } finally {
    clearTimeout(keepAlive);
  }
  // A clear "no" from the server stays a normal error, and so does any problem on a read
  globalThis.fetch = answer('{"code":"invalid","message":"Name is too short.","details":{},"request_id":"srv-2"}', 422);
  await assert.rejects(api('/users', { method: 'POST', body: {} }), (err) => err.status === 422 && err.message === 'Name is too short.');
  globalThis.fetch = answer('Gateway timeout', 504, 'text/html');
  await assert.rejects(api('/tasks'), (err) => err.status === 504);
  await assert.rejects(api('/boards/preview', { method: 'POST', body: {}, safeToRepeat: true }), (err) => err.status === 504);
});

// ---------- partner types: "broker" is shown as "Referral partner" (UI step 4) ----------
const { PARTNER_TYPES, partnerLabel } = await load('partners');

test('partnerLabel shows "Referral partner" for the saved value "broker"', () => {
  assert.equal(partnerLabel('broker'), 'Referral partner');
  assert.equal(partnerLabel('forwarder'), 'Freight forwarder');
});

test('partnerLabel shows an unknown saved value as it is (never blank)', () => {
  assert.equal(partnerLabel('reseller'), 'reseller');
});

test('partner labels are the same here and in the backend (content_service.PARTNER_LABELS)', () => {
  const py = readFileSync(fileURLToPath(new URL('../../backend/app/services/content_service.py', import.meta.url)), 'utf8');
  const dict = py.match(/PARTNER_LABELS = \{([\s\S]*?)\}/)?.[1] ?? '';
  const backend = Object.fromEntries([...dict.matchAll(/"(\w+)": "([^"]+)"/g)].map((m) => [m[1], m[2]]));
  assert.deepEqual(backend, Object.fromEntries(PARTNER_TYPES));
});

test('partner types keep the values the API accepts, and no label says "Broker"', () => {
  assert.deepEqual(PARTNER_TYPES.map(([value]) => value), ['agent', 'broker', 'forwarder', 'distributor', 'other']);
  assert.ok(PARTNER_TYPES.every(([, label]) => !/broker/i.test(label)));
});

// ---------- site pictures on Cloudflare R2 (shared/lib/assets.ts) ----------
const { asset } = await load('assets');
const R2 = 'https://pub-test.r2.dev';

test('asset: pictures and flags move to R2 when an address is set', () => {
  assert.equal(asset('/images/products/wafer-time.jpg', R2), `${R2}/images/products/wafer-time.jpg`);
  assert.equal(asset('/flags/in.svg', R2), `${R2}/flags/in.svg`);
});

test('asset: unchanged without an address, and for anything that is not a site picture', () => {
  assert.equal(asset('/images/kjs/logo/Kjs.png', ''), '/images/kjs/logo/Kjs.png');
  assert.equal(asset('/images/kjs/logo/Kjs.png'), '/images/kjs/logo/Kjs.png'); // NEXT_PUBLIC_ASSET_BASE not set in tests
  for (const p of ['/api/v1/public/files/12', '/imagesX/a.jpg', '/products/coffee', '']) assert.equal(asset(p, R2), p, p);
});

// ---------- offer badge (UI step 6): "Up to X% OFF", only when staff set an offer ----------
const assetsSource = readFileSync(srcFile('assets.ts'), 'utf8').replace(/export /g, '');
const catalogueLib = await load('catalogue', '', assetsSource);
const { offerLabel, imageOf, isUploaded, rangeText } = catalogueLib;

// `parent`: the category it sits inside, as the API sends it (config/catalogue.ini [catalogue.groups])
const GROUP = { 'chocolate-bars': 'confectionery', wafers: 'confectionery', biscuits: 'confectionery', 'marshmallow-cakes': 'confectionery' };
const cat = (slug, name = slug, parent = GROUP[slug] ?? null) => ({ id: 1, slug, name, description: '', product_count: 1, parent });

test('rangeText: the visible top-level categories in words, or the full range without a list', () => {
  assert.equal(rangeText([cat('coffee', 'Coffee')]), 'coffee');
  assert.equal(rangeText([cat('coffee', 'Coffee'), cat('health-drinks', 'Health drinks'), cat('wafers', 'Wafers')]), 'coffee and health drinks');
  assert.equal(rangeText([cat('coffee', 'Coffee'), cat('tea', 'Tea'), cat('confectionery', 'Confectionery')]), 'coffee, tea and confectionery');
  assert.equal(rangeText(null), 'coffee, health drinks and confectionery');
});

test('a new group needs no code: the top level follows the parent each category gets from the API', () => {
  // tea = green-tea, black-tea in config/catalogue.ini: the API sends parent: 'tea' on both
  assert.equal(rangeText([cat('tea', 'Tea'), cat('green-tea', 'Green tea', 'tea'), cat('black-tea', 'Black tea', 'tea')]), 'tea');
  // wafers moved out of its group in catalogue.ini (parent null): a top-level category again
  assert.equal(rangeText([cat('coffee', 'Coffee'), cat('wafers', 'Wafers', null)]), 'coffee and wafers');
});

test('imageOf: own site paths only (served from public/ when no R2 address is set)', () => {
  assert.equal(imageOf({ image_path: '/images/products/x.jpg' }), '/images/products/x.jpg');
  for (const bad of ['', 'https://evil.example/x.jpg', '//evil.example/x.jpg']) assert.equal(imageOf({ image_path: bad }), null, bad);
});

test('imageOf: the image path first, else the uploaded photo, never an outside address', () => {
  const photo = '/api/v1/public/files/7';
  assert.equal(imageOf({ image_path: '/images/products/x.jpg', photo_url: photo }), '/images/products/x.jpg');
  assert.equal(imageOf({ image_path: '', photo_url: photo }), photo);
  assert.equal(imageOf({ image_path: '', photo_url: null }), null);
  assert.equal(imageOf({ image_path: '', photo_url: 'https://evil.example/x.jpg' }), null);
  assert.equal(isUploaded(photo), true);
  assert.equal(isUploaded('/images/products/x.jpg'), false);
});

test('offerLabel: "Up to X% OFF" for a set offer, nothing otherwise', () => {
  assert.equal(offerLabel(20), 'Up to 20% OFF');
  for (const none of [null, undefined, 0]) assert.equal(offerLabel(none), null, String(none));
});

// ---------- phone code and country pickers (UI step 7) ----------
const countriesData = readFileSync(srcFile('countries-data.ts'), 'utf8').replace('export const', 'const');
const countriesLib = await load('countries', '', countriesData);
const { filterCountries, composePhone, splitPhone, phoneLooksValid, countryByName, COUNTRIES } = countriesLib;
const names = (list) => list.map((c) => c.name);

test('countries: every country / region once, with a phone code', () => {
  assert.ok(COUNTRIES.length > 240);
  assert.equal(new Set(COUNTRIES.map((c) => c.code)).size, COUNTRIES.length);
  assert.ok(COUNTRIES.every((c) => /^[A-Z]{2}$/.test(c.code) && /^\d{1,4}$/.test(c.dial) && c.name));
});

test('picker search: a letter shows the countries starting with it', () => {
  const a = filterCountries('a');
  // Accents don't count (Åland Islands is an A); later words don't count for one letter
  assert.ok(a.length > 5 && a.every((c) => c.name.normalize('NFD').toLowerCase().startsWith('a')), names(a).join());
  assert.ok(names(filterCountries('ind')).includes('India'));
  assert.ok(names(filterCountries('emirates')).includes('United Arab Emirates')); // a later word too
});

test('picker search: a digit (with or without +) shows the codes starting with it', () => {
  const nine = filterCountries('9');
  assert.ok(nine.length > 5 && nine.every((c) => c.dial.startsWith('9')));
  assert.ok(names(filterCountries('+91')).includes('India'));
  assert.ok(names(filterCountries('97')).includes('United Arab Emirates'));
  assert.equal(filterCountries('').length, COUNTRIES.length);
});

test('composePhone saves "+code number"; an empty number saves nothing', () => {
  assert.equal(composePhone('91', ' 98765 43210 '), '+91 98765 43210');
  assert.equal(composePhone('91', '   '), '');
});

test('splitPhone reads a saved phone back (main country for shared codes)', () => {
  assert.deepEqual(splitPhone('+971 50 123 4567'), { code: 'AE', number: '50 123 4567' });
  assert.deepEqual(splitPhone('+1 415 555 0100'), { code: 'US', number: '415 555 0100' });
  assert.deepEqual(splitPhone('+1 416 555 0100', 'CA'), { code: 'CA', number: '416 555 0100' }); // keeps the picked one
  assert.deepEqual(splitPhone('98765 43210'), { code: 'IN', number: '98765 43210' }); // old numbers without a code
  assert.deepEqual(splitPhone(''), { code: 'IN', number: '' });
  // Saved without a space after the code: the code is found, the number keeps its own digits (review)
  assert.deepEqual(splitPhone('+919876543210'), { code: 'IN', number: '9876543210' });
  assert.deepEqual(splitPhone('+971501234567'), { code: 'AE', number: '501234567' });
});

test('phoneLooksValid: digits and spaces, 6 to 15 digits counting the code, like the server (empty is fine)', () => {
  for (const ok of ['', '98765 43210', '50-123-4567', '(020) 7946 0958']) assert.ok(phoneLooksValid(ok, '91'), ok);
  for (const bad of ['abc123', '123', '98765x43210']) assert.ok(!phoneLooksValid(bad, '91'), bad);
  // 13 digits: fine with +91 (15 in all), too long with +971 (16 in all), as the server counts (review)
  assert.ok(phoneLooksValid('1234567890123', '91'));
  assert.ok(!phoneLooksValid('1234567890123', '971'));
});

test('countryByName finds a saved country (the country field stores the name)', () => {
  assert.equal(countryByName('United Arab Emirates')?.code, 'AE');
  assert.equal(countryByName('Atlantis'), undefined);
});

test('savedPhoneOk: a remembered phone passes the same rule as the server, or must be typed again (PR #16 review)', () => {
  const { savedPhoneOk } = countriesLib;
  for (const ok of ['', '+91 98765 43210', '9876543210', '+44 (020) 7946 0958']) assert.ok(savedPhoneOk(ok), ok);
  for (const bad of ['call me after 6', '12345', '+1 2345 6789 0123 4567']) assert.ok(!savedPhoneOk(bad), bad);
});

test('country names are stored right, accents included (no garbled text), and are found by search', () => {
  assert.ok(!COUNTRIES.some((c) => /Ã|â€/.test(c.name)), COUNTRIES.filter((c) => /Ã|â€/.test(c.name)).map((c) => c.name).join());
  assert.ok(names(filterCountries('türk')).includes('Türkiye'));
  assert.ok(names(filterCountries('reunion')).includes('Réunion'));
});

// ---------- Sidebar group order (drag and drop, saved in the browser) ----------
const { sortByOrder, moveGroup } = await load('nav-order');
const GROUPS = ['My work', 'Admin', 'People', 'Sales', 'Website', 'System'];

test('sidebar groups follow the saved order; a group the saved order does not know goes to the end', () => {
  assert.deepEqual(sortByOrder(GROUPS, [], GROUPS), GROUPS);
  assert.deepEqual(sortByOrder(['My work', 'Sales', 'System'], ['System', 'My work'], GROUPS), ['System', 'My work', 'Sales']);
});

test('moving a group puts it at the chosen place, and keeps the places of groups this person cannot see', () => {
  // Admin sees all six: Sales to the top
  assert.deepEqual(moveGroup(GROUPS, GROUPS, GROUPS, 'Sales', 0), ['Sales', 'My work', 'Admin', 'People', 'Website', 'System']);
  // An employee sees only My work and Sales: the hidden groups stay in the saved list, after them
  const next = moveGroup(['My work', 'Sales'], GROUPS, GROUPS, 'Sales', 0);
  assert.deepEqual(next.slice(0, 2), ['Sales', 'My work']);
  assert.deepEqual([...next].sort(), [...GROUPS].sort());
  // Past the end: last place
  assert.deepEqual(moveGroup(GROUPS, GROUPS, GROUPS, 'My work', 99).at(-1), 'My work');
});

// ---------- Who may open which admin page (shells/portal/nav.ts): rules apart from the menu ----------
// Stubs: every area on, so these tests are about permissions only (areas have their own tests).
// Loaded inside the tests, so on older code (SRC_DIR) only these tests fail, not the whole file.
let navMod;
const navLib = async () => (navMod ??= await load('nav', 'function canSee() { return true; } function areaOfPath() { return null; }'));

// What each admin page needed on main before this change (7 Dec, from the menu links), written out by hand so a
// changed rule is noticed here, not copied from the code under test.
const BEFORE = {
  '/admin/dashboard': ['staff.approve'], '/admin/approvals': ['staff.approve', 'attendance.manage', 'files.approve'],
  '/admin/users': ['staff.approve'], '/admin/team-attendance': ['attendance.manage'],
  '/admin/monitoring': ['monitoring.view', 'monitoring.approve'], '/admin/holidays': ['calendar.edit'],
  '/admin/leads': ['leads.view', 'leads.view_all', 'leads.assign'], // 13 Dec: only sends people to the one Leads page
  '/admin/order-boards': ['boards.manage'], '/admin/auto-assign': ['assign.manage'],
  '/admin/products': ['catalog.edit'], '/admin/website': ['content.edit', 'leads.view_all'],
  '/admin/website-builder': ['website.layout'], '/admin/koko': ['content.edit'],
  '/admin/analytics': ['staff.approve', 'insights.view'], '/admin/alerts': ['staff.approve'],
  '/admin/complaints': ['staff.approve'], '/admin/audit': ['audit.view'], '/admin/settings': ['staff.approve'],
  '/admin/settings/roles': ['roles.manage'],
  '/admin/people': ['people.view', 'people.manage'], // new 7 Dec (step 6): Employees › Team
  '/admin/settings/jobs': ['jobs.manage'], // new 11 Dec (plan B3): Settings › Background jobs
  '/admin/settings/protected': ['roles.manage'], // new 11 Dec (plan F): Settings › Protected permissions
  '/admin/ticket-settings': ['tickets.manage'], // new 11 Dec: Settings › Ticket settings (super admin)
  '/admin/leads-hub': ['leads.view', 'leads.view_all', 'leads.assign'], // 12 Dec; 13 Dec: only redirects
};
const EVERY_PERM = [...new Set(Object.values(BEFORE).flat())];

test('page rules: every admin page opens for exactly the same permissions as before', async () => {
  const nav = await navLib();
  for (const [path, perms] of Object.entries(BEFORE)) {
    assert.equal(nav.mayOpen(path, []), false, `${path} with no permission`);
    for (const p of perms) assert.equal(nav.mayOpen(path, [p]), true, `${path} with ${p}`);
    for (const p of EVERY_PERM.filter((x) => !perms.includes(x))) assert.equal(nav.mayOpen(path, [p]), false, `${path} with only ${p}`);
  }
});

test('page rules: every admin page in the app has a rule (a new page without one would be closed to everyone)', async () => {
  const nav = await navLib();
  // Any page file (page.tsx / .ts / .jsx / .js) with an /admin segment, in any route group or none
  const pages = readdirSync(join(SRC, 'app'), { recursive: true }).map((p) => '/' + String(p).split('\\').join('/'))
    .filter((p) => /\/page\.[jt]sx?$/.test(p) && /\/admin\//.test(p))
    .map((p) => p.replace(/^.*?\/admin\//, '/admin/').replace(/\/?page\.[jt]sx?$/, '')
      .replace(/\[[^\]]+\]/g, 'x')); // /admin/users/[id] -> /admin/users/x
  assert.ok(pages.length >= 19, `found only ${pages.length} admin pages`);
  // Every page in the (admin) route group (it renders in the admin frame) must live under /admin, or no rule covers it
  const inGroup = readdirSync(join(SRC, 'app'), { recursive: true }).map((p) => '/' + String(p).split('\\').join('/'))
    .filter((p) => p.includes('/(admin)/') && /\/page\.[jt]sx?$/.test(p));
  for (const p of inGroup) assert.match(p, /\/\(admin\)\/admin\//, `${p}: an (admin) page outside /admin`);
  for (const p of pages) assert.ok(nav.mayOpen(p, EVERY_PERM), `${p} has no rule in PAGES (nav.ts)`);
});

test('page rules: a page that leaves the menu keeps its lock; an admin path with no rule is refused', async () => {
  const nav = await navLib();
  // Take links out of the menu for real (as the later steps will), then put them back
  const group = nav.NAV.find((g) => g.group === 'Employees');
  const saved = [...group.items];
  group.items.splice(0, group.items.length, ...saved.filter((i) => !['/admin/approvals', '/admin/monitoring'].includes(i.href)));
  try {
    assert.ok(!nav.navFor({ permissions: EVERY_PERM, modules: {} }).flatMap((g) => g.items).some((i) => i.href === '/admin/approvals'));
    for (const p of ['/admin/approvals', '/admin/monitoring']) {
      assert.equal(nav.mayOpen(p, []), false, `${p} without its link, no permission`);
      assert.equal(nav.mayOpen(p, ['leads.view']), false, `${p} without its link, an unrelated permission`);
      assert.equal(nav.mayOpen(p, ['staff.approve']), p === '/admin/approvals', `${p} without its link, staff.approve`);
    }
  } finally {
    group.items.splice(0, group.items.length, ...saved);
  }
  // No rule: refused even with every permission (before: let through)
  for (const p of ['/admin/new-page', '/admin/usersX', '/admin', '/admin/'])
    assert.equal(nav.mayOpen(p, EVERY_PERM), false, p);
  // Every menu link to an admin page needs exactly what its page needs
  // ...and so does every tab to an admin page (All Enquiries is a tab of Leads, not a menu link)
  // (a link with tabs needs any of its tabs': checked per tab)
  const linksAndTabs = nav.NAV.flatMap((g) => g.items).flatMap((i) => (i.tabs ? i.tabs : [i]));
  for (const i of linksAndTabs.filter((i) => i.href.startsWith('/admin')))
    assert.deepEqual(i.perm, nav.PAGES.find((r) => r.path === i.href)?.perm, i.href);
});

test('page rules: sub-pages, the longest match, a locale, a trailing slash; non-admin pages are open', async () => {
  const nav = await navLib();
  assert.equal(nav.mayOpen('/admin/users/12', ['staff.approve']), true);
  // A sub-page follows ITS page's rule: every other permission together doesn't open it
  for (const p of ['/admin/users/new', '/admin/users/12'])
    assert.equal(nav.mayOpen(p, EVERY_PERM.filter((x) => x !== 'staff.approve')), false, p);
  assert.equal(nav.mayOpen('/admin/order-boards/ABC117-3', ['boards.manage']), true);
  assert.equal(nav.mayOpen('/admin/order-boards/ABC117-3', ['assign.manage', 'leads.view_all']), false);
  // Roles needs roles.manage, not the staff.approve of /admin/settings (both ways, and below it)
  assert.equal(nav.mayOpen('/admin/settings/roles', ['staff.approve']), false);
  assert.equal(nav.mayOpen('/admin/settings/roles/x', ['staff.approve']), false);
  assert.equal(nav.mayOpen('/admin/settings/roles', ['roles.manage']), true);
  assert.equal(nav.mayOpen('/admin/settings', ['roles.manage']), false);
  // Background jobs needs jobs.manage: staff.approve (Settings) and an admin's usual permissions are not enough
  assert.equal(nav.mayOpen('/admin/settings/jobs', ['staff.approve', 'roles.manage']), false);
  assert.equal(nav.mayOpen('/admin/settings/jobs', ['jobs.manage']), true);
  // /admin/website-builder is not under /admin/website
  assert.equal(nav.mayOpen('/admin/website-builder', ['content.edit']), false);
  // A locale prefix never skips the check: lower or upper case, with a region
  assert.equal(nav.mayOpen('/en/admin/users', ['staff.approve']), true);
  for (const p of ['/en/admin/users', '/EN/admin/users', '/en-in/admin/users', '/En-IN/admin/users/12', '/en/admin',
    '/zh-hant/admin/users', '/fil/admin/users', '/es-419/admin/users'])
    assert.equal(nav.mayOpen(p, []), false, p);
  assert.equal(nav.mayOpen('/admin/users/', ['staff.approve']), true);
  assert.equal(nav.mayOpen('/admin/users/', []), false);
  for (const p of ['/employee/dashboard', '/en/employee/me', '/', '/administrator', '/products'])
    assert.equal(nav.mayOpen(p, []), true, p);
});

test('All approvals: out of the menu, still opens for every approver; Today shows its button to the right people', async () => {
  const nav = await navLib();
  assert.ok(!nav.NAV.flatMap((g) => g.items).some((i) => i.href === '/admin/approvals'), 'All approvals is still in the menu');
  for (const p of ['staff.approve', 'attendance.manage', 'files.approve']) assert.equal(nav.mayOpen('/admin/approvals', [p]), true, p);
  assert.equal(nav.mayOpen('/admin/approvals', ['leads.view', 'monitoring.approve']), false);
  // Today's button: approves something AND can't open the dashboard (admins use the dashboard's button)
  assert.equal(nav.approvalsOnToday(['attendance.manage']), true);
  assert.equal(nav.approvalsOnToday(['files.approve', 'leads.view']), true);
  assert.equal(nav.approvalsOnToday(['staff.approve']), false); // has the dashboard
  assert.equal(nav.approvalsOnToday(['staff.approve', 'attendance.manage']), false);
  assert.equal(nav.approvalsOnToday([]), false);
  assert.equal(nav.approvalsOnToday(['leads.view', 'monitoring.approve']), false); // unlocks are on Monitoring
  // Nobody who may approve is left with no way in: the dashboard or Today's button
  for (const perms of [['staff.approve'], ['attendance.manage'], ['files.approve'], ['attendance.manage', 'files.approve']])
    assert.ok(nav.mayOpen('/admin/dashboard', perms) || nav.approvalsOnToday(perms), String(perms));
});

test('My work: My activity and Profile left the menu; their pages still open and are in OFF_MENU (× way out)', async () => {
  const nav = await navLib();
  const links = nav.NAV.flatMap((g) => g.items).map((i) => i.href);
  for (const p of ['/employee/monitoring', '/employee/me', '/admin/approvals']) {
    assert.ok(!links.includes(p), `${p} is still in the menu`);
    assert.ok(nav.OFF_MENU.includes(p), `${p} left the menu but has no × way out`);
  }
  // Every OFF_MENU page is really out of the menu, and opens for someone (no dead entries)
  for (const p of nav.OFF_MENU) {
    assert.ok(!links.includes(p), `${p} is in OFF_MENU and in the menu`);
    assert.ok(nav.mayOpen(p, EVERY_PERM), p);
  }
  for (const p of ['/employee/monitoring', '/employee/me']) assert.equal(nav.mayOpen(p, []), true, p); // everyone's own
  // Chat and Today stay (Vineet, 7 Dec: chat as it is)
  for (const p of ['/employee/dashboard', '/employee/chat']) assert.ok(links.includes(p), p);
  const staff = nav.navFor({ permissions: [], modules: {} }).flatMap((g) => g.items).map((i) => i.label);
  assert.deepEqual(staff, ['Today', 'Chat', 'Attendance', 'My batches', 'My order boards', 'Tasks & Track']);
});

test('Lead & Task: Leads is one page (13 Dec), no tabs; the old lead lists only send people there', async () => {
  const nav = await navLib();
  const group = nav.NAV.find((g) => g.group === 'Lead & Task');
  assert.ok(group, 'no Lead & Task group');
  assert.ok(!nav.NAV.some((g) => g.group === 'Lead Management'));
  assert.deepEqual(group.items.map((i) => i.label), ['Leads', 'Tasks & Track']);
  assert.equal(nav.LEAD_TABS, undefined); // the tabs are gone: Website / Koko / Internal are a filter on the page
  const links = nav.NAV.flatMap((g) => g.items).map((i) => i.href);
  for (const p of ['/admin/leads', '/admin/leads-hub', '/employee/contacts', '/employee/koko-leads', '/employee/internal-leads'])
    assert.ok(!links.includes(p), `${p} still a link`);
  const leadsLink = (perms) => nav.navFor({ permissions: perms, modules: {} }).flatMap((g) => g.items).find((i) => i.label === 'Leads');
  assert.equal(leadsLink(['leads.view']).href, '/employee/leads');
  assert.equal(leadsLink(['leads.view']).tabs, undefined);
  assert.equal(leadsLink(['leads.view']).badge, 'leads'); // new leads on the link; per source on the page's chips
  assert.equal(leadsLink([]), undefined);
  assert.equal(leadsLink(['monitoring.view']), undefined);
  // Who only sees all leads, or only gives them out (leads.assign may come alone), keeps the link
  assert.equal(leadsLink(['leads.view_all']).href, '/employee/leads');
  assert.equal(leadsLink(['leads.assign']).href, '/employee/leads');
  // The old admin lead pages redirect: anyone who works leads may open them (never a refused page from a bookmark)
  for (const p of ['/admin/leads', '/admin/leads-hub']) {
    for (const perm of ['leads.view', 'leads.view_all', 'leads.assign']) assert.equal(nav.mayOpen(p, [perm]), true, `${p} ${perm}`);
    assert.equal(nav.mayOpen(p, []), false, p);
  }
});

test('renamed groups keep their saved place and open / closed state', async () => {
  const nav = await navLib();
  assert.deepEqual(nav.renamedOrder(['Lead Management', 'My work', 'Employees']), ['Lead & Task', 'My work', 'Employees']);
  assert.deepEqual(nav.renamedOrder(['Lead & Task', 'Lead Management', 'My work']), ['Lead & Task', 'My work']); // once
  assert.deepEqual(nav.renamedOrder([]), []);
  assert.deepEqual(nav.renamedOpen({ 'Lead Management': true, 'My work': false }), { 'Lead & Task': true, 'My work': false });
  assert.deepEqual(nav.renamedOpen({ 'Lead Management': true, 'Lead & Task': false }), { 'Lead & Task': false }); // new wins
  // Every new name is a real group (a typo would silently lose people's order)
  for (const name of Object.values(nav.RENAMED_GROUPS)) assert.ok(nav.NAV.some((g) => g.group === name), name);
});

// A second copy of nav.ts with areas that can be switched off (me.modules[area] === false = off)
let navAreaMod;
const navAreas = async () => (navAreaMod ??= await load('shells/portal/nav', `
  function canSee(me, area) { return !area || me.modules?.[area] !== false; }
  function areaOfPath(p) {
    const under = (x) => p === x || p.startsWith(x + '/');
    if (under('/admin/monitoring') || under('/employee/monitoring')) return 'monitoring';
    if (under('/admin/people')) return 'people';
    if (under('/employee/attendance') || under('/admin/team-attendance')) return 'attendance';
    return null;
  }`));

test('Employees: one link with People · Team · Monitoring, each tab with its permission; Holidays stays', async () => {
  const nav = await navLib();
  const group = nav.NAV.find((g) => g.group === 'Employees');
  assert.deepEqual(group.items.map((i) => i.label), ['Employees', 'Holidays']);
  const links = nav.NAV.flatMap((g) => g.items).map((i) => i.href);
  for (const p of ['/admin/monitoring', '/admin/team-attendance', '/admin/approvals']) assert.ok(!links.includes(p), `${p} still its own link`);
  assert.deepEqual(nav.EMPLOYEE_TABS.map((t) => [t.label, t.href]),
    [['People', '/admin/users'], ['Team', '/admin/people'], ['Monitoring', '/admin/monitoring']]);
  const me = (perms, modules = {}) => ({ permissions: perms, modules });
  const tabs = (perms) => nav.tabsFor(nav.EMPLOYEE_TABS, me(perms)).map((t) => t.label);
  assert.deepEqual(tabs(['staff.approve']), ['People']);
  assert.deepEqual(tabs(['people.view']), ['Team']);
  assert.deepEqual(tabs(['people.manage']), ['Team']);
  assert.deepEqual(tabs(['monitoring.approve']), ['Monitoring']);
  assert.deepEqual(tabs(['staff.approve', 'people.view', 'monitoring.view']), ['People', 'Team', 'Monitoring']);
  assert.deepEqual(tabs(['leads.view']), []);
  // The menu link: opens the first tab; alone, it's named for what it is and carries that tab's count
  const link = (perms, modules) => nav.navFor(me(perms, modules)).flatMap((g) => g.items).find((i) => i.tabs?.some((t) => t.href === '/admin/people' || t.href === '/admin/users' || t.href === '/admin/monitoring'));
  assert.deepEqual([link(['staff.approve']).label, link(['staff.approve']).href], ['Employees', '/admin/users']);
  assert.deepEqual([link(['people.view']).label, link(['people.view']).href], ['Employees', '/admin/people']);
  const mon = link(['monitoring.view']);
  assert.deepEqual([mon.label, mon.href, mon.badge], ['Employee Monitoring', '/admin/monitoring', 'monitoring']);
  assert.equal(link(['staff.approve']).badge, undefined); // no monitoring: no monitoring count on the link
  assert.equal(link(['staff.approve', 'people.view']).badge, undefined); // two tabs, neither Monitoring: no count
  assert.equal(mon.icon, 'history'); // alone, Monitoring keeps its own icon
  assert.equal(link(['staff.approve']).icon, 'users');
  const all = link(['staff.approve', 'people.view', 'monitoring.view']);
  assert.deepEqual([all.label, all.href, all.badge], ['Employees', '/admin/users', 'monitoring']);
  assert.equal(link(['leads.view']), undefined);
  // Every tab someone sees opens for them
  for (const perms of [['staff.approve'], ['people.view'], ['people.manage'], ['monitoring.view'], ['monitoring.approve']])
    for (const t of nav.tabsFor(nav.EMPLOYEE_TABS, me(perms))) assert.ok(nav.mayOpen(t.href, perms), `${t.href} ${perms}`);
  assert.equal(nav.mayOpen('/admin/people', ['staff.approve']), false);
  assert.deepEqual(nav.EMPLOYEE_TABS.map((t) => t.badge ?? null), [null, null, 'monitoring']);
});

test('Employees and Attendance: a switched-off area hides its tab (and the link if nothing is left)', async () => {
  const nav = await navAreas();
  const me = (perms, modules) => ({ permissions: perms, modules });
  const labels = (tabs, perms, modules) => nav.tabsFor(tabs, me(perms, modules)).map((t) => t.label);
  const every = ['staff.approve', 'people.view', 'monitoring.view', 'attendance.manage'];
  assert.deepEqual(labels(nav.EMPLOYEE_TABS, every, { monitoring: false }), ['People', 'Team']);
  assert.deepEqual(labels(nav.EMPLOYEE_TABS, every, { people: false }), ['People', 'Monitoring']);
  assert.deepEqual(labels(nav.EMPLOYEE_TABS, ['monitoring.view'], { monitoring: false }), []);
  const links = (perms, modules) => nav.navFor(me(perms, modules)).flatMap((g) => g.items).map((i) => i.label);
  assert.ok(!links(['monitoring.view'], { monitoring: false }).includes('Employee Monitoring'));
  assert.ok(!links(['monitoring.view'], { monitoring: false }).includes('Employees'));
  // Attendance switched off: no Attendance link at all
  assert.ok(!links(['attendance.manage'], { attendance: false }).includes('Attendance'));
  assert.ok(links(['attendance.manage'], {}).includes('Attendance'));
});

test('Attendance (My work): Mine for everyone, Team for attendance.manage; the link is always "Attendance"', async () => {
  const nav = await navLib();
  const me = (perms) => ({ permissions: perms, modules: {} });
  const work = (perms) => nav.navFor(me(perms)).find((g) => g.group === 'My work').items;
  const att = (perms) => work(perms).find((i) => i.href === '/employee/attendance' || i.href === '/admin/team-attendance');
  assert.deepEqual([att([]).label, att([]).href], ['Attendance', '/employee/attendance']); // staff: Mine only, no tab bar
  assert.deepEqual(nav.tabsFor(nav.ATTENDANCE_TABS, me([])).map((t) => t.label), ['Mine']);
  assert.deepEqual(nav.tabsFor(nav.ATTENDANCE_TABS, me(['attendance.manage'])).map((t) => t.label), ['Mine', 'Team']);
  assert.deepEqual([att(['attendance.manage']).label, att(['attendance.manage']).href], ['Attendance', '/employee/attendance']);
  assert.equal(nav.mayOpen('/admin/team-attendance', []), false);
  // No more "My attendance"
  assert.ok(!nav.NAV.flatMap((g) => g.items).some((i) => i.label === 'My attendance'));
});

test('menu: each person sees only links they may open; empty groups are left out', async () => {
  const nav = await navLib();
  const staff = nav.navFor({ permissions: ['leads.view'], modules: {} });
  assert.deepEqual(staff.map((g) => g.group), ['My work', 'Lead & Task']);
  assert.ok(!staff.flatMap((g) => g.items).some((i) => i.href === '/admin/leads'));
  for (const perms of [[], ['leads.view'], ['attendance.manage'], ['files.approve'], EVERY_PERM])
    for (const i of nav.navFor({ permissions: perms, modules: {} }).flatMap((g) => g.items))
      assert.ok(nav.mayOpen(i.href, perms), `${i.href} shown but can't be opened with ${perms}`);
});

// ---------- Portal session: remembered account + approvals signal (PR #17 review) ----------
const session = await load('portal-session', 'function pokeUpdates() { globalThis.__pokes = (globalThis.__pokes ?? 0) + 1; }');

test('the remembered account is forgotten (login page, log out), so a new person never sees the old one', () => {
  const A = { id: 1, name: 'A', email: 'a@kjsindia.com', role: 'admin', permissions: [] };
  session.rememberAccount(A, session.accountEpoch());
  assert.equal(session.rememberedAccount()?.name, 'A');
  session.forgetAccount();
  assert.equal(session.rememberedAccount(), null);
});

test('a "who am I" answer asked before a log out cannot bring the old account back (PR #17 review)', () => {
  const A = { id: 1, name: 'A', email: 'a@kjsindia.com', role: 'admin', permissions: [] };
  const askedAt = session.accountEpoch(); // the question leaves
  session.forgetAccount(); // log out while it is on its way
  session.rememberAccount(A, askedAt); // the slow answer arrives
  assert.equal(session.rememberedAccount(), null);
});

test('approvalsChanged() asks for updates at once (the sidebar badge drops now, not in 30 s)', () => {
  globalThis.__pokes = 0;
  session.approvalsChanged();
  assert.equal(globalThis.__pokes, 1);
});

// ---------- in-page file preview (shared/lib/preview.ts, order boards PR 2) ----------
const previewLib = await load('preview');
const { previewKind, colName } = previewLib;

test('previewKind: how each uploaded type is shown', () => {
  const k = (name, content_type) => previewKind({ name, content_type });
  assert.equal(k('po.pdf', 'application/pdf'), 'pdf');
  assert.equal(k('label.PNG', 'image/png'), 'image');
  assert.equal(k('prices.csv', 'text/csv'), 'sheet');
  assert.equal(k('plan.XLSX', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'), 'sheet');
  assert.equal(k('old.xls', 'application/vnd.ms-excel'), 'none'); // old Excel can't be read in the browser: Download
  assert.equal(k('spec.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'), 'word');
  assert.equal(k('notes.txt', 'text/plain'), 'text');
  for (const [n, t] of [['old.doc', 'application/msword'], ['all.zip', 'application/zip'], ['noext', 'text/plain']]) {
    assert.equal(k(n, t), 'none', n);
  }
});

test('colName: Excel column letters', () => {
  assert.deepEqual([0, 1, 25, 26, 27, 51, 52, 701, 702].map(colName), ['A', 'B', 'Z', 'AA', 'AB', 'AZ', 'BA', 'ZZ', 'AAA']);
});

test('safeLinks: only web and email links keep their address in a Word preview', () => {
  const { safeLinks } = previewLib;
  assert.equal(safeLinks('<a href="https://kjsindia.com">a</a>'), '<a href="https://kjsindia.com">a</a>');
  assert.equal(safeLinks('<a href="mailto:x@y.in">m</a>'), '<a href="mailto:x@y.in">m</a>');
  for (const bad of ['javascript:alert(1)', 'JavaScript:alert(1)', ' javascript:x', 'java\tscript:x', 'data:text/html,x', 'vbscript:x', '//evil.com', 'file:///c:/x']) {
    assert.equal(safeLinks(`<a href="${bad}">b</a>`), '<a>b</a>', bad);
  }
});

test('safeLinks: jumps inside the document (footnotes, contents) keep working', () => {
  const { safeLinks } = previewLib;
  assert.equal(safeLinks('<a href="#footnote-1">1</a>'), '<a href="#footnote-1">1</a>');
  assert.equal(safeLinks('<a href="#x&quot;y">b</a>'), '<a>b</a>');
});

// ---------- Excel and CSV preview, read in the browser (shared/lib/preview.ts, FilePreview.tsx) ----------
const { cellText, numberText, limitRows, excelSheets, parseCsv, csvDelimiter, decodeCsv, csvSheets, ExcelNumber } = previewLib;

test('cellText: dates in UTC the Indian way, times alone, yes/no, text', () => {
  assert.equal(cellText(new Date(Date.UTC(2026, 10, 20))), '20-Nov-2026');
  assert.equal(cellText(new Date(Date.UTC(2026, 10, 20, 14, 30))), '20-Nov-2026 14:30');
  assert.equal(cellText(new Date(Date.UTC(1899, 11, 31, 9, 5))), '09:05'); // a time alone: Excel's day 0
  assert.equal(cellText(new Date(Date.UTC(1899, 11, 30, 9, 5, 7))), '09:05:07');
  assert.equal(cellText(new Date(NaN)), '');
  assert.equal(cellText(new Date(Date.UTC(1904, 0, 1, 12))), '12:00'); // a time alone in an old Mac (1904) file
  assert.equal(cellText(new Date(Date.UTC(1904, 0, 1))), '01-Jan-1904'); // a real date that day stays a date
  assert.equal(cellText(new Date(Date.UTC(2026, 10, 20, 14, 29, 59, 999.7))), '20-Nov-2026 14:30'); // rounded, not cut
  assert.equal(cellText(new Date(Date.UTC(1899, 11, 31, 23, 59, 59, 600))), '00:00'); // a time alone stays a time
  assert.equal(cellText(new Date(Date.UTC(1904, 0, 1, 23, 59, 59, 600))), '00:00');
  assert.equal(cellText(new Date(Date.UTC(2026, 0, 1, 23, 59, 59, 600))), '02-Jan-2026'); // a real date rolls over, as Excel
  assert.equal(cellText(true), 'TRUE');
  assert.equal(cellText(false), 'FALSE');
  assert.equal(cellText(null), '');
  assert.equal(cellText('  चाय ₹120  '), 'चाय ₹120');
  assert.equal(cellText('x'.repeat(2000)).length, 500);
});

test('numberText: whole numbers exactly as written, float noise like Excel', () => {
  assert.equal(cellText(new ExcelNumber('12345678901234567')), '12345678901234567'); // no lost digits
  assert.equal(numberText('9876543210'), '9876543210');
  assert.equal(numberText('-42'), '-42');
  assert.equal(numberText('0.30000000000000004'), '0.3');
  assert.equal(numberText('0.125'), '0.125'); // 12.5% shows as 0.125: formats are not applied
  assert.equal(numberText('1.23E-7'), '1.23e-7');
  assert.equal(numberText('1234.5'), '1234.5');
  assert.equal(numberText('NaN?'), 'NaN?'); // not a number: shown as it is
});

test('limitRows: rows and columns cut at the limit, empty ends dropped, empty rows inside kept', () => {
  const L = { rows: 3, cols: 2, sheets: 20, cell: 500 };
  assert.deepEqual(limitRows([['a', ''], [], ['b'], [], ['']], L), { rows: [['a'], [], ['b']], cut: false });
  assert.deepEqual(limitRows([['1'], ['2'], ['3'], ['4']], L), { rows: [['1'], ['2'], ['3']], cut: true });
  assert.equal(limitRows([['1'], ['2'], ['3'], [''], [], ['late']], L).cut, true); // more after empty rows
  assert.equal(limitRows([['1'], ['2'], ['3'], [''], []], L).cut, false); // only empty rows after: not cut
  assert.deepEqual(limitRows([['a', 'b', 'c']], L), { rows: [['a', 'b']], cut: true });
  assert.deepEqual(limitRows([['a', 'b', '', '']], L), { rows: [['a', 'b']], cut: false }); // padding is no column
  assert.deepEqual(limitRows([['a', '', '', 'far']], L), { rows: [['a']], cut: true }); // a far cell: cut
  assert.deepEqual(limitRows([[], [], [], ['late']], L), { rows: [], cut: true }); // empty start: "first rows are empty"
});

test('parseCsv: quotes, separators, line breaks, cells as written', () => {
  assert.deepEqual(parseCsv('a,b\r\n1,2\n'), [['a', 'b'], ['1', '2']]);
  assert.deepEqual(parseCsv('"x, y","say ""hi""",z\n'), [['x, y', 'say "hi"', 'z']]);
  assert.deepEqual(parseCsv('"line\none",2\n'), [['line\none', '2']]); // a line break inside quotes
  assert.deepEqual(parseCsv('code,date\n1-2,03/04\n'), [['code', 'date'], ['1-2', '03/04']]); // never a date
  assert.deepEqual(parseCsv('5" pipe,x\n'), [['5" pipe', 'x']]); // a quote inside a cell is just a character
  assert.deepEqual(parseCsv('a,b\n\nc,d'), [['a', 'b'], [], ['c', 'd']]); // no line break at the end: last row kept
  assert.deepEqual(parseCsv(''), []);
  assert.equal(csvDelimiter('a;b;c\n1,5;2;3'), ';');
  assert.equal(csvDelimiter('a\tb\n'), '\t');
  assert.equal(csvDelimiter('"a;b",c\n'), ','); // separators inside quotes don't count
  assert.equal(csvDelimiter('just one column\n'), ',');
  assert.equal(csvDelimiter('Pipe 2" dia;Size;Qty\na;b;c'), ';'); // an inch mark is no quote
  assert.equal(csvDelimiter('"a"";b"\tc\td\n'), '\t'); // "" inside quotes, then tabs
});

test('CSV files: ₹ and Hindi in UTF-8 (BOM dropped), Windows-encoded files too', () => {
  const utf8 = new TextEncoder().encode('﻿नाम,कीमत\nचाय,₹120\n');
  assert.deepEqual(csvSheets(utf8), [{ name: 'Sheet1', rows: [['नाम', 'कीमत'], ['चाय', '₹120']], cut: false }]);
  const win = new Uint8Array([0x43, 0x61, 0x66, 0xe9, 0x3b, 0x80, 0x35, 0x0a]); // "Café;€5" in Windows-1252
  assert.equal(decodeCsv(win), 'Café;€5\n');
  assert.deepEqual(csvSheets(win)[0].rows, [['Café', '€5']]);
  const utf16 = new Uint8Array([0xff, 0xfe, 0x61, 0, 0x2c, 0, 0x39, 0x09, 0x0a, 0]); // "a,ह" in UTF-16 (Excel "Unicode Text")
  assert.deepEqual(csvSheets(utf16)[0].rows, [['a', 'ह']]);
});

test('Excel preview: a real .xlsx read by read-excel-file (as the page does), formats not applied', async () => {
  const { default: readExcelFile } = await import('read-excel-file/universal-single-thread');
  const file = readFileSync(fileURLToPath(new URL('./fixtures/preview.xlsx', import.meta.url)));
  const buf = file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength); // an ArrayBuffer, as the page passes
  const sheets = excelSheets(await readExcelFile(buf, { parseNumber: (text) => new ExcelNumber(text) }));
  assert.deepEqual(sheets.map((s) => s.name), ['Prices', 'Notes']);
  const cells = Object.fromEntries(sheets[0].rows.slice(1).map(([k, v]) => [k, v ?? '']));
  assert.equal(cells.pct, '0.125'); // 12.5% in Excel: the format is not applied
  assert.equal(cells.money, '1234.5');
  assert.equal(cells.id, '987654321012345'); // 15 digits: the most Excel itself keeps
  assert.equal(cells.float, '0.3');
  assert.equal(cells.day, '20-Nov-2026');
  assert.equal(cells.stamp, '20-Nov-2026 14:30');
  assert.equal(cells.clock, '09:05');
  assert.equal(cells.yes, 'TRUE');
  assert.equal(cells.hindi, 'चाय ₹120');
  assert.equal(cells.code, '1-2');
  assert.notEqual(cells.formula, '=B3*2'); // never the formula itself
  assert.deepEqual(sheets[1], { name: 'Notes', rows: [['ok']], cut: false });
  // Sheets past the limit are not shown
  assert.equal(excelSheets([{ sheet: 'A', data: [] }, { sheet: 'B', data: [] }], { rows: 9, cols: 9, sheets: 1, cell: 500 }).length, 1);
});

// Every package comes from npm: a package downloaded from another website can stop the server's build (SheetJS
// came from cdn.sheetjs.com, which our server can't reach: every deploy hung at npm ci).
test('package-lock: every package comes from registry.npmjs.org; no SheetJS', () => {
  const lock = JSON.parse(readFileSync(fileURLToPath(new URL('../package-lock.json', import.meta.url)), 'utf8'));
  const outside = Object.entries(lock.packages)
    .filter(([, p]) => p.resolved && !p.resolved.startsWith('https://registry.npmjs.org/'))
    .map(([name, p]) => `${name} from ${p.resolved}`);
  assert.deepEqual(outside, [], 'a package from outside npm');
  assert.equal(lock.packages['node_modules/xlsx'], undefined);
});

// ---------- Portal areas switched on / off (shared/lib/modules.ts, config/modules.ini) ----------
test('api: a 404 "module_off" tells the portal frame; other errors do not', async () => {
  const before = moduleOffCalls();
  globalThis.fetch = answer('{"code":"not_found","message":"Not found"}', 404);
  await assert.rejects(api('/boards/X'), (err) => err.status === 404);
  assert.equal(moduleOffCalls(), before);
  globalThis.fetch = answer('{"code":"module_off","message":"Not yet","details":{"module":"order_boards"}}', 404);
  await assert.rejects(api('/boards'), (err) => err.status === 404 && err.body.code === 'module_off');
  assert.equal(moduleOffCalls(), before + 1);
});

const { areaOfPath, canSee } = await load('modules');

test('areaOfPath finds the area of a portal page, with or without a language prefix', () => {
  assert.equal(areaOfPath('/employee/order-boards'), 'order_boards');
  assert.equal(areaOfPath('/en/employee/order-boards/ABC1'), 'order_boards');
  assert.equal(areaOfPath('/admin/holidays?year=2026'), null); // always on: ticket and board deadlines need holidays
  assert.equal(areaOfPath('/admin/auto-assign'), 'batches');
  assert.equal(areaOfPath('/admin/koko'), 'website_admin');
  assert.equal(areaOfPath('/employee/order-boardsX'), null); // whole page names only
  assert.equal(areaOfPath('/employee/dashboard'), null); // My day: always on
  assert.equal(areaOfPath('/admin/leads'), null); // leads: always on
  assert.equal(areaOfPath('/employee/chat?c=4'), 'chat');
});

test('canSee: only an area the server says false is hidden', () => {
  const me = { modules: { order_boards: false, audit: true } };
  assert.equal(canSee(me, 'order_boards'), false);
  assert.equal(canSee(me, 'audit'), true);
  assert.equal(canSee(me, 'batches'), true); // not in the answer (older server): shown
  assert.equal(canSee(me, null), true); // no area: always on
  assert.equal(canSee({}, 'order_boards'), true);
});

test('canSee: people is hidden unless the server says true (mid-deploy its API may not be there)', () => {
  assert.equal(canSee({ modules: {} }, 'people'), false);
  assert.equal(canSee({}, 'people'), false);
  assert.equal(canSee({ modules: { people: false } }, 'people'), false);
  assert.equal(canSee({ modules: { people: true } }, 'people'), true);
});

// ---------- chat: @mentions shown in bold ----------
const { mentionParts, mentionIds } = await load('chat', 'const useEffect = () => {}; const useRef = () => ({}); const useState = (v) => [v, () => {}]; const api = async () => ({});');

test('mentionParts marks each @Name, longest names first ("Ram" inside "Ram Kumar")', () => {
  assert.deepEqual(mentionParts('hi @Ram Kumar and @Ram', ['Ram', 'Ram Kumar']), [
    { text: 'hi ', mention: false }, { text: '@Ram Kumar', mention: true },
    { text: ' and ', mention: false }, { text: '@Ram', mention: true },
  ]);
});

test('mentionParts leaves text without mentions alone, and names with regex characters are safe', () => {
  assert.deepEqual(mentionParts('no one here', []), [{ text: 'no one here', mention: false }]);
  assert.deepEqual(mentionParts('ask @A.B (x)', ['A.B (x)']), [{ text: 'ask ', mention: false }, { text: '@A.B (x)', mention: true }]);
  assert.deepEqual(mentionParts('mail AxB', ['A.B']), [{ text: 'mail AxB', mention: false }]);
});

test('mentionParts: a name must end where the match ends ("@Ramesh" is not "@Ram"; Hindi vowel signs)', () => {
  assert.deepEqual(mentionParts('hi @Ramesh', ['Ram']), [{ text: 'hi @Ramesh', mention: false }]);
  assert.deepEqual(mentionParts('@Ram, ok?', ['Ram']), [{ text: '@Ram', mention: true }, { text: ', ok?', mention: false }]);
  assert.deepEqual(mentionParts('@राम ji', ['राम']), [{ text: '@राम', mention: true }, { text: ' ji', mention: false }]);
  assert.deepEqual(mentionParts('@रामा ji', ['राम']), [{ text: '@रामा ji', mention: false }]); // "ा" continues the word
});

test('mentionIds: only the people really mentioned (the ids sent to the server)', () => {
  const people = [{ id: 1, name: 'Ram' }, { id: 2, name: 'Ram Kumar' }, { id: 3, name: 'Meena' }];
  assert.deepEqual(mentionIds('hi @Ram Kumar', people), [2]);
  assert.deepEqual(mentionIds('@Ram and @Ram Kumar', people), [1, 2]);
  assert.deepEqual(mentionIds('@Ramesh @Meena!', people), [3]);
  assert.deepEqual(mentionIds('no mentions', people), []);
});

// ---------- The portal's one "anything new?" check (shared/lib/updates.ts) ----------
const { createUpdatesStore, UPDATE_EVERY_MS } = await load('updates', '',
  'const useEffect = () => {}, useRef = () => ({}), useSyncExternalStore = () => null; const api = () => Promise.resolve(null);');

function fakeEnv(answers) {
  const env = { calls: 0, visible: true, timers: [], cleared: [], pending: [] };
  env.fetch = () => {
    env.calls++;
    const next = answers.shift();
    return next instanceof Promise ? next : next === 'fail' ? Promise.reject(new Error('down')) : Promise.resolve(next);
  };
  env.isVisible = () => env.visible;
  env.setInterval = (fn, ms) => { env.timers.push({ fn, ms }); return env.timers.length; };
  env.clearInterval = (t) => env.cleared.push(t);
  return env;
}
const counters = (n) => ({ notifications: n, approvals: null, chat: 0, leads: null });
const settle = () => new Promise((r) => setTimeout(r, 0));

test('updates: checks every 30 s, and only while the tab is in front', async () => {
  assert.equal(UPDATE_EVERY_MS, 30_000);
  const env = fakeEnv([counters(0), counters(0), counters(1)]);
  const s = createUpdatesStore(env);
  s.subscribe(() => {});
  assert.equal(env.calls, 1); // first check at once
  assert.equal(env.timers[0].ms, 30_000);
  env.visible = false;
  env.timers[0].fn();
  assert.equal(env.calls, 1); // hidden tab: no request
  env.visible = true;
  env.timers[0].fn();
  s.onVisible();
  assert.equal(env.calls, 3);
});

test('updates: listeners hear only real changes; a failed check changes nothing', async () => {
  const env = fakeEnv([counters(2), counters(2), 'fail', counters(3)]);
  const s = createUpdatesStore(env);
  let heard = 0;
  s.subscribe(() => heard++);
  await settle();
  assert.equal(heard, 1); // null -> 2
  await s.check();
  assert.equal(heard, 1); // still 2: nobody reloads
  await s.check();
  assert.deepEqual(s.get(), counters(2)); // the failed check kept the last good numbers
  await s.check();
  assert.equal(heard, 2);
  assert.equal(s.get().notifications, 3);
});

test('updates: a slow older answer cannot overwrite a newer one', async () => {
  let release;
  const slow = new Promise((r) => { release = r; });
  const env = fakeEnv([slow, counters(5)]);
  const s = createUpdatesStore(env);
  s.subscribe(() => {});
  await s.check(); // the newer answer arrives first
  release(counters(1)); // then the older one
  await settle();
  assert.equal(s.get().notifications, 5);
});

test('updates: the timer stops when nothing listens; reset forgets the numbers', async () => {
  const env = fakeEnv([counters(4), counters(4)]);
  const s = createUpdatesStore(env);
  const stopA = s.subscribe(() => {});
  const stopB = s.subscribe(() => {});
  assert.equal(env.calls, 1); // one check for the whole tab, not one per component
  await settle();
  stopA();
  assert.deepEqual(env.cleared, []);
  stopB();
  assert.deepEqual(env.cleared, [1]);
  s.reset();
  assert.equal(s.get(), null);
});

// ---------- Reporting To search (shared/lib/people.ts) ----------
const { matchPeople, enterPick } = await load('people');

test('matchPeople: finds by name or employee code, any case; starts-with first; at most 8', () => {
  const people = [
    { id: 1, name: 'Ravi Kumar', employee_code: 'E-104' },
    { id: 2, name: 'Arjun Ravichandran', employee_code: 'E-201' },
    { id: 3, name: 'Meena Iyer', employee_code: 'KJS-007' },
  ];
  assert.deepEqual(matchPeople(people, 'ravi').map((p) => p.id), [1, 2]); // "Ravi…" before "…ravi…"
  assert.deepEqual(matchPeople(people, 'kjs-0').map((p) => p.id), [3]); // by employee code
  assert.deepEqual(matchPeople(people, '  MEENA ').map((p) => p.id), [3]);
  assert.deepEqual(matchPeople(people, 'zz'), []);
  const many = Array.from({ length: 20 }, (_, i) => ({ id: i, name: `Person ${i}` }));
  assert.equal(matchPeople(many, '').length, 8);
});

test('enterPick: Enter picks only a highlighted match, never the first one by itself', () => {
  const m = [{ id: 1, name: 'Ravi' }, { id: 2, name: 'Meena' }];
  assert.equal(enterPick(-1, m), null); // just focused, nothing typed or highlighted
  assert.equal(enterPick(1, m).id, 2);
  assert.equal(enterPick(0, []), null); // nothing matches
});

test('updates: check() says whether its numbers are the current ones', async () => {
  let release;
  const env = fakeEnv([new Promise((r) => { release = r; }), counters(2), 'fail']);
  const s = createUpdatesStore(env);
  const older = s.check();
  assert.equal(await s.check(), true); // the newer answer
  release(counters(1));
  assert.equal(await older, false); // overtaken: not current
  assert.equal(await s.check(), false); // failed
});

// ---------- server-wake: the API sleeps when unused (Render free plan) and wakes slowly ----------
const { serverAwake, waitForServer } = await load('server-wake');
const renderLoading = async () => new Response('<html>Application loading</html>', { status: 503, headers: { 'content-type': 'text/html' } });
const ourHealth = async () => new Response('{"status":"ok","service":"kjs-api"}', { status: 200, headers: { 'content-type': 'application/json' } });

test('serverAwake: only our own JSON counts, not the hosting’s loading page', async () => {
  globalThis.fetch = renderLoading;
  assert.equal(await serverAwake(), false);
  globalThis.fetch = async () => new Response('<html>ok</html>', { status: 200, headers: { 'content-type': 'text/html' } });
  assert.equal(await serverAwake(), false, 'a 200 that is not our JSON');
  globalThis.fetch = async () => { throw new TypeError('network'); };
  assert.equal(await serverAwake(), false);
  globalThis.fetch = ourHealth;
  assert.equal(await serverAwake(), true);
});

test('waitForServer: waits while it wakes, tells once, then goes on', async () => {
  let asks = 0, told = 0;
  globalThis.fetch = async () => (++asks < 3 ? renderLoading() : ourHealth());
  assert.equal(await waitForServer({ stepMs: 5, limitMs: 1000, onWaiting: () => told++ }), true);
  assert.equal(asks, 3);
  assert.equal(told, 1, 'the "waking up" message is shown once, not on every ask');
});

test('waitForServer: awake at once = no "waking up" message', async () => {
  let told = 0;
  globalThis.fetch = ourHealth;
  assert.equal(await waitForServer({ onWaiting: () => told++ }), true);
  assert.equal(told, 0);
});

test('waitForServer: gives up after the limit', async () => {
  globalThis.fetch = renderLoading;
  assert.equal(await waitForServer({ stepMs: 5, limitMs: 30 }), false);
});

test('api: the hosting’s 503 loading page says "starting up", not "Something went wrong"', async () => {
  globalThis.fetch = renderLoading;
  await assert.rejects(api('/auth/login', { method: 'POST', body: {}, safeToRepeat: true }),
    (err) => err instanceof ApiFailure && err.status === 503 && err.body.code === 'server_waking' && /starting up/.test(err.message));
  // our own 503 (JSON) keeps our message
  globalThis.fetch = answer('{"code":"jobs_stalled","message":"Background jobs have stopped.","details":{},"request_id":"r"}', 503);
  await assert.rejects(api('/x'), (err) => err.body.code === 'jobs_stalled');
});

// ---------- Website insights tracker (shared/lib/insights.ts) ----------
const insights = await load('insights');

test('insights: enquiry forms count as their button; other sources do not', () => {
  assert.equal(insights.buttonForSource('price_sheet'), 'price_sheet');
  assert.equal(insights.buttonForSource('spec_pdf'), 'spec_sheet');
  assert.equal(insights.buttonForSource('sample'), 'sample_quote');
  assert.equal(insights.buttonForSource('quote'), 'sample_quote');
  assert.equal(insights.buttonForSource('enquiry_form'), null);
  assert.equal(insights.buttonForSource(undefined), null);
});

test('insights: phone and WhatsApp links count without a tag; other links do not', () => {
  assert.equal(insights.linkButton('tel:+919703735666'), 'call');
  assert.equal(insights.linkButton('https://wa.me/919703735666?text=hi'), 'whatsapp');
  assert.equal(insights.linkButton('https://evil.example/wa.me/1'), null);
  assert.equal(insights.linkButton('/products/x'), null);
  assert.equal(insights.linkButton(null), null);
});

test('insights: only another site counts as a source, and only its address is sent', () => {
  assert.equal(insights.outsideReferrer('https://www.google.com/search?q=my+name', 'kjsindia.com'), 'https://www.google.com');
  assert.equal(insights.outsideReferrer('https://kjsindia.com/products', 'kjsindia.com'), undefined);
  assert.equal(insights.outsideReferrer('', 'kjsindia.com'), undefined);
  assert.equal(insights.outsideReferrer('not a link', 'kjsindia.com'), undefined);
});

test('insights: a search is recorded once, when long enough, at most 100 characters', () => {
  assert.equal(insights.searchToRecord('  Instant   Coffee ', '', 2), 'instant coffee');
  assert.equal(insights.searchToRecord('instant coffee', 'instant coffee', 2), null); // same as last time
  assert.equal(insights.searchToRecord('a', '', 2), null);
  assert.equal(insights.searchToRecord('x'.repeat(70000), '', 2).length, 100);
});

test('insights: batches keep the size limits; one huge event never blocks the others', () => {
  const page = (n) => ({ kind: 'page', path: `/p${n}` });
  assert.deepEqual(insights.batches([1, 2, 3].map(page), 2).map((b) => b.length), [2, 1]);
  const huge = { kind: 'page', path: '/' + 'x'.repeat(60000) };
  const out = insights.batches([page(1), huge, page(2)], 20, 48000);
  assert.deepEqual(out, [[page(1), page(2)]]);
});

function fakeBrowser() {
  const sent = [];
  const listeners = {};
  globalThis.fetch = async (url, init) => { sent.push({ url, body: JSON.parse(init.body), keepalive: init.keepalive }); return new Response(null, { status: 204 }); };
  globalThis.document = { visibilityState: 'visible', addEventListener: (k, fn) => { listeners[k] = fn; }, removeEventListener: () => {} };
  globalThis.window.addEventListener = () => {};
  globalThis.window.removeEventListener = () => {};
  globalThis.window.location.pathname = '/';
  globalThis.sessionStorage = { getItem: () => null, setItem: () => {} };
  return { sent, listeners };
}
const CONF = { on: true, send_every_seconds: 60, max_events_per_send: 2, search_pause_ms: 10, min_search_chars: 2, buttons: ['call'] };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

test('insights: events wait until sent, at most max_events_per_send per request', () => {
  const { sent, listeners } = fakeBrowser();
  insights.track({ kind: 'page', path: '/' }); // not started yet: ignored
  const stop = insights.startInsights(CONF);
  try {
    insights.track({ kind: 'page', path: '/' });
    insights.track({ kind: 'click', path: '/', button: 'made_up' }); // not a counted button: ignored
    assert.equal(sent.length, 0); // waits for the timer or the tab hiding
    insights.track({ kind: 'click', path: '/', button: 'call' }); // the queue is full (2): sent now
    assert.equal(sent.length, 1);
    assert.equal(sent[0].url, '/api/v1/public/insights/events');
    assert.deepEqual(sent[0].body.events.map((e) => e.kind), ['page', 'click']);
    assert.match(sent[0].body.visit_id, /^[A-Za-z0-9-]{8,40}$/);
    assert.equal(sent[0].keepalive, false); // a normal request while the visitor is on the page
    insights.track({ kind: 'page', path: '/contact' });
    document.visibilityState = 'hidden';
    listeners.visibilitychange(); // tab hidden: sent at once, able to finish after the page closes
    assert.equal(sent.length, 2);
    assert.equal(sent[1].keepalive, true);
  } finally {
    stop();
  }
});

test('insights: switched off, nothing is collected or sent', () => {
  const { sent } = fakeBrowser();
  const stop = insights.startInsights({ ...CONF, on: false });
  try {
    insights.track({ kind: 'page', path: '/' });
    insights.track({ kind: 'page', path: '/' });
    insights.flush(true);
    assert.equal(sent.length, 0);
  } finally {
    stop();
  }
});

test('insights: a search keeps the page it was typed on; a cleared or abandoned search is not sent', async () => {
  const { sent } = fakeBrowser();
  const stop = insights.startInsights({ ...CONF, max_events_per_send: 1 });
  try {
    insights.trackSearch('wafers', 4);
    window.location.pathname = '/products/wafer'; // a result opened before the pause ended
    await wait(30);
    assert.deepEqual(sent.map((x) => x.body.events[0]), [{ kind: 'search', path: '/', query: 'wafers', results: 4 }]);
    insights.trackSearch('instant cof', 0);
    insights.cancelSearch(); // the box was cleared
    await wait(30);
    assert.equal(sent.length, 1);
    insights.trackSearch('matcha', 0);
  } finally {
    stop(); // stopping forgets the waiting search too
  }
  await wait(30);
  assert.equal(sent.length, 1);
});

// ---------- Product items (R19) ----------
test('items: the Admin box reads and writes one item per line, and names a wrong line instead of dropping it', () => {
  const { itemsFromLines, itemsToLines, itemsOf } = catalogueLib;
  const items = [{ no: '801', variant: 'Hazelnut', weight: '25 g', pieces: 24, per_case: 6 }, { no: '802', variant: '', weight: '40 g', pieces: 12, per_case: 8 }];
  const text = itemsToLines(items);
  assert.equal(text, '801 | Hazelnut | 25 g | 24 | 6\n802 |  | 40 g | 12 | 8');
  assert.deepEqual(itemsFromLines(text + '\n\n'), { items });
  assert.match(itemsFromLines('801 | Hazelnut | 25 g | 24\n').error, /line 1/);
  assert.match(itemsFromLines('ok | | 1 g | 1 | 1\n80 1 | | 25 g | 24 | 6').error, /line 2/);
  assert.match(itemsFromLines('801 | | 25 g | 0 | 6').error, /line 1/);
  // its own list first; an older answer's description lines still work
  assert.equal(itemsOf({ description: '', items })[0].perCase, '6');
  assert.equal(itemsOf({ description: '• Item 9: 5 g, 2 pieces per box, 3 per case' })[0].no, '9');
});

test('items: an emptied list stays empty, and the same number twice is named', () => {
  const { itemsFromLines, itemsOf } = catalogueLib;
  assert.deepEqual(itemsOf({ description: '• Item 9: 5 g, 2 pieces per box, 3 per case', items: [] }), []);
  assert.match(itemsFromLines('801 | | 25 g | 24 | 6\n801 | x | 30 g | 24 | 6').error, /line 2: item 801/);
});

// ---------- monitoring: one employee's day ----------
const day1 = await load('person');
const span1 = (start, end, kind, source = 'app') => ({ start, end, kind, source });

test('day bar: India time, kept inside the day, joined where it touches, sites left out, breaks on top', () => {
  const day = '2026-12-01';
  assert.equal(day1.minuteOfDay('2026-12-01T04:00:00Z', day), 570); // 09:30 IST
  assert.equal(day1.minuteOfDay('2026-11-30T10:00:00Z', day), 0);
  assert.equal(day1.minuteOfDay('2026-12-02T10:00:00+00:00', day), 1440);
  const list = day1.segments({ day, breaks: [{ start: '2026-12-01T07:00:00Z', end: '2026-12-01T07:30:00Z' }, { start: '2026-12-01T08:00:00Z', end: null }], bar: [
    span1('2026-12-01T04:10:00Z', '2026-12-01T04:20:00Z', 'productive'), span1('2026-12-01T04:00:00Z', '2026-12-01T04:10:00Z', 'productive'),
    span1('2026-12-01T04:00:00Z', '2026-12-01T04:20:00Z', 'unproductive', 'web'), span1('2026-12-01T04:20:00Z', '2026-12-01T04:30:00Z', 'idle'),
    span1('2026-12-01T04:30:00Z', '2026-12-01T04:30:00Z', 'idle'), span1('2026-12-01T05:00:00Z', '2026-12-01T05:10:00Z', 'something new')] });
  assert.deepEqual(list, [{ from: 570, to: 590, kind: 'productive' }, { from: 590, to: 600, kind: 'idle' }, { from: 630, to: 640, kind: 'neutral' }, { from: 750, to: 780, kind: 'break' }]);
});
test('day bar: shows 9 to 18, wider when needed', () => {
  assert.deepEqual(day1.hoursShown([]), { from: 540, to: 1080 });
  assert.deepEqual(day1.hoursShown([{ from: 455, to: 1130, kind: 'idle' }]), { from: 420, to: 1140 });
  assert.equal(day1.clock(1439.9), '23:59');
});
test('one employee: a failed laptop part keeps the last one of the same person and day', () => {
  const ok = { user: { id: 1 }, day: '2026-12-01', link: 'ok', laptop: { a: 1 }, bar: [1], timeline: [{ at: '2026-12-01T05:00:00Z', from: 'laptop', text: 'x' }, { at: '2026-12-01T04:00:00Z', from: 'crm', text: 'old' }] };
  const down = { ...ok, link: 'down', laptop: null, bar: [], timeline: [{ at: '2026-12-01T06:00:00Z', from: 'crm', text: 'new' }] };
  const kept = day1.keepLaptop(ok, down);
  assert.deepEqual([kept.link, kept.laptop, kept.bar, kept.timeline.map((i) => i.text)], ['stale', { a: 1 }, [1], ['new', 'x']]);
  assert.equal(day1.keepLaptop(kept, down).link, 'stale');
  assert.equal(day1.keepLaptop({ ...ok, day: '2026-11-30' }, down), down);
  assert.equal(day1.keepLaptop({ ...ok, user: { id: 2 } }, down), down);
  assert.equal(day1.keepLaptop(null, down), down);
  assert.equal(day1.keepLaptop(down, ok), ok);
});
test('one employee: the day is in the address, only a real past day', () => {
  assert.equal(day1.personLink(5, '2026-11-30'), '/admin/monitoring?tab=person&person=5&date=2026-11-30');
  assert.equal(day1.personLink(null), '/admin/monitoring?tab=person');
  for (const bad of [null, '', 'x', '2026-12-01', '2026-12-02', '2026-13-01', '2026-02-31']) assert.equal(day1.pastDay(bad, '2026-12-01'), null, String(bad));
  assert.equal(day1.pastDay('2026-11-30', '2026-12-01'), '2026-11-30');
});
test('screenshots: gone after the days they are kept', () => {
  assert.equal(day1.shotsGone('2026-11-01', '2026-12-01', 30), false);
  assert.equal(day1.shotsGone('2026-10-31', '2026-12-01', 30), true);
});

// ---------- monitoring: reports ----------
const rep = await load('monitoring-report');
const repRow = (id, department, laptop) => ({ user_id: id, name: `P${id}`, department, attendance: null, work: null, laptop });

test('reports: departments once each, A to Z, and the filter', () => {
  const people = [repRow(1, 'Stores', null), repRow(2, 'Sales', null), repRow(3, 'Sales', null), repRow(4, '', null)];
  assert.deepEqual(rep.departments(people), ['Sales', 'Stores']);
  assert.deepEqual(rep.inDepartment(people, 'Sales').map((p) => p.user_id), [2, 3]);
  assert.equal(rep.inDepartment(people, '').length, 4);
});
test('reports: an average day is split into productive, other and idle', () => {
  const bars = rep.dayBars([repRow(1, '', { days: 2, locks: 0, productive_pct: 80, worked_min: 450, active_min: 350, idle_min: 50, productive_min: 300, neutral_min: 30, unproductive_min: 20 }), repRow(2, '', null)]);
  assert.deepEqual(bars, [{ id: 1, name: 'P1', productive: 300, other: 50, idle: 50 }]);
});
test('reports: per day never divides by nothing', () => {
  assert.equal(rep.perDay(900, 2), 450);
  assert.equal(rep.perDay(0, 0), null);
});

// ---------- monitoring: the one live connection per tab ----------
const { createMonitorStream, createMonitorCount, stateLabel, minutes, FALLBACK_REFRESH_SECONDS } = await load('monitoring', '',
  'const useEffect = () => {}, useRef = () => ({}), useSyncExternalStore = () => null, api = () => {};');

function fakeSources() {
  const opened = [], timers = [];
  return {
    opened, timers,
    setTimeout(fn, ms) { const t = { fn, ms }; timers.push(t); return t; },
    clearTimeout(t) { const i = timers.indexOf(t); if (i >= 0) timers.splice(i, 1); },
    run() { timers.splice(0).forEach((t) => t.fn()); },
    open(url) {
      const s = { url, handlers: {}, closed: false, close() { this.closed = true; }, addEventListener(t, fn) { this.handlers[t] = fn; } };
      opened.push(s);
      return s;
    },
  };
}

test('monitoring stream: opens once for many listeners and closes with the last one', () => {
  const env = fakeSources();
  const s = createMonitorStream(env);
  const offA = s.subscribe(() => {});
  const offB = s.subscribe(() => {});
  assert.equal(env.opened.length, 1);
  assert.equal(env.opened[0].url, '/api/v1/monitoring/stream');
  offA();
  assert.equal(env.opened[0].closed, false);
  offB();
  assert.equal(env.opened[0].closed, true);
});

test('monitoring stream: passes each change on and takes the refresh time from hello', () => {
  const env = fakeSources();
  const s = createMonitorStream(env);
  const heard = [];
  s.subscribe((c) => heard.push(c));
  assert.equal(s.refreshSeconds(), FALLBACK_REFRESH_SECONDS);
  env.opened[0].handlers.hello({ data: '{"refresh_seconds": 30}' });
  assert.equal(s.refreshSeconds(), 30);
  env.opened[0].handlers.changed({ data: '{"what": "unlock"}' });
  env.opened[0].handlers.changed({ data: 'not json' }); // ignored, never thrown
  assert.deepEqual(heard, ['unlock']);
});

test('monitoring stream: a hidden tab holds no connection; back in view it reconnects and reloads', () => {
  const env = fakeSources();
  const s = createMonitorStream(env);
  const heard = [];
  const off = s.subscribe((c) => heard.push(c));
  s.setVisible(false);
  assert.equal(env.opened[0].closed, true); // browsers allow six connections: hidden tabs must not use them up
  s.setVisible(true);
  s.setVisible(true); // a second event opens nothing more
  assert.equal(env.opened.length, 2);
  assert.deepEqual(heard, ['live', 'unlock', 'alerts', 'bell']); // what was missed while hidden
  off();
  s.setVisible(false);
  s.setVisible(true);
  assert.equal(env.opened.length, 2); // nobody listens: no connection
});

test('monitoring stream: opened in a hidden tab, it connects only once in view', () => {
  const env = fakeSources();
  const s = createMonitorStream(env);
  s.setVisible(false);
  s.subscribe(() => {});
  assert.equal(env.opened.length, 0);
  s.setVisible(true);
  assert.equal(env.opened.length, 1);
});

test('monitoring stream: refused (a deploy), it tries again, waiting longer each time, and then reloads everything', () => {
  const env = fakeSources();
  const s = createMonitorStream(env);
  const heard = [];
  const off = s.subscribe((c) => heard.push(c));
  env.opened[0].handlers.hello({ data: '{}' });
  const refuse = (i) => { env.opened[i].readyState = 2; env.opened[i].handlers.error({}); };
  env.opened[0].readyState = 0;
  env.opened[0].handlers.error({}); // a dropped connection: the browser retries that by itself
  assert.equal(env.timers.length, 0);
  refuse(0);
  assert.deepEqual(env.timers.map((t) => t.ms), [2000]);
  env.run();
  refuse(1);
  assert.deepEqual(env.timers.map((t) => t.ms), [4000]);
  env.run();
  assert.equal(env.opened.length, 3);
  assert.deepEqual(heard, []);
  env.opened[2].handlers.hello({ data: '{}' }); // back: what changed meanwhile was missed
  assert.deepEqual(heard, ['live', 'unlock', 'alerts', 'bell']);
  refuse(2);
  assert.deepEqual(env.timers.map((t) => t.ms), [2000]); // it worked in between: short wait again
  off();
  assert.equal(env.timers.length, 0); // nobody listens: no more tries
  env.opened[2].handlers.error({});
  assert.equal(env.timers.length, 0);
});

test('monitoring stream: refused at the first try (a deploy), everything reloads once it connects', () => {
  const env = fakeSources();
  const s = createMonitorStream(env);
  const heard = [];
  s.subscribe((c) => heard.push(c));
  env.opened[0].readyState = 2;
  env.opened[0].handlers.error({});
  env.run();
  env.opened[1].handlers.hello({ data: '{}' });
  assert.deepEqual(heard, ['live', 'unlock', 'alerts', 'bell']);
});

test('monitoring stream: while waiting to try again, nothing else opens a connection', () => {
  const env = fakeSources();
  const s = createMonitorStream(env);
  s.subscribe(() => {});
  env.opened[0].readyState = 2;
  env.opened[0].handlers.error({});
  s.subscribe(() => {});
  assert.equal(env.opened.length, 1);
  s.setVisible(false);
  assert.equal(env.timers.length, 0); // a hidden tab doesn't try
  s.setVisible(true);
  assert.equal(env.opened.length, 2);
});

test('monitoring badge: adds up, keeps the newest answer, hides when monitoring is down', async () => {
  const answers = [];
  const c = createMonitorCount(() => new Promise((ok, fail) => answers.push({ ok, fail })));
  let told = 0;
  c.subscribe(() => { told++; });
  const a = c.load(), b = c.load();
  answers[1].ok({ waiting: 2, alerts: null });
  await b;
  answers[0].ok({ waiting: 9, alerts: 9 }); // an older, slower answer
  await a;
  assert.equal(c.get(), 2);
  assert.equal(told, 1);
  const d = c.load();
  answers[2].fail(new Error('down'));
  await d;
  assert.equal(c.get(), null);
  const e = c.load();
  c.clear(); // logged out meanwhile
  answers[3].ok({ waiting: 5, alerts: 1 });
  await e;
  assert.equal(c.get(), null);
});

test('monitoring labels', () => {
  assert.equal(stateLabel('LOCKED'), 'Locked');
  assert.equal(stateLabel('SOMETHING_NEW'), 'SOMETHING_NEW');
  assert.equal(minutes(45), '45 min');
  assert.equal(minutes(125.4), '2 h 5 min');
  assert.equal(minutes(null), '0 min');
});

// ---------- pop-ups for new notifications ----------
const { createPopups, isUrgent } = await load('notice-popups');
const note = (id, kind = 'lead.assigned') => ({ id, kind, title: `n${id}`, body: '', link: '/x', read: false, created_at: '' });
const ids = (p) => p.shown.map((n) => n.id);
const memory = () => { const all = new Set(); return { has: (id) => all.has(id), add: (xs) => xs.forEach((x) => all.add(x)) }; };

test('pop-ups: what was unread at login stays in the bell, what comes later pops up once', () => {
  const p = createPopups(memory(), 3);
  assert.deepEqual(ids(p.update([note(2), note(1)])), []);
  assert.deepEqual(ids(p.update([note(3), note(2), note(1)])), [3]);
  assert.deepEqual(ids(p.update([note(3), note(2), note(1)])), [3]); // not twice
  assert.deepEqual(ids(p.close(3)), []);
  assert.deepEqual(ids(p.update([note(3), note(2), note(1)])), []); // closed: not again
});

test('pop-ups: at most max, the rest are counted, and the count goes with the last one', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  const v = p.update([5, 4, 3, 2, 1].map((i) => note(i)));
  assert.deepEqual([ids(v), v.more], [[5, 4, 3], 2]);
  p.close(5); p.close(4);
  assert.equal(p.close(3).more, 0);
});

test('pop-ups: read or settled elsewhere, it goes away', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  assert.deepEqual(ids(p.update([note(1, 'monitoring.lock.requested')])), [1]);
  assert.deepEqual(ids(p.update([])), []);
});

test('pop-ups: an urgent one is never pushed out by ordinary ones', () => {
  const p = createPopups(memory(), 2);
  p.update([]);
  const urgent = note(1, 'monitoring.lock.requested');
  assert.ok(isUrgent(urgent) && !isUrgent(note(2)));
  p.update([urgent]);
  assert.deepEqual(ids(p.update([note(4), note(3), note(2), urgent])), [1, 4]);
});

test('pop-ups: two tabs show one notification once', () => {
  const shared = memory();
  const a = createPopups(shared, 3), b = createPopups(shared, 3);
  a.update([]); b.update([]);
  assert.deepEqual(ids(a.update([note(7)])), [7]);
  assert.deepEqual(ids(b.update([note(7)])), []);
  assert.deepEqual(ids(b.update([note(8), note(7)])), [8]);
});

test('pop-ups: one read while another comes (the same count) still pops up', () => {
  const p = createPopups(memory(), 3);
  p.update([note(1)]);
  assert.deepEqual(ids(p.update([note(2)])), [2]);
});

// Review of #162
const urgentNote = (id) => note(id, 'monitoring.lock.requested');

test('pop-ups: more urgent ones than places: the rest wait for a place, longest waiting first', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  const v = p.update([4, 3, 2, 1].map(urgentNote));
  assert.deepEqual([ids(v), v.more], [[1, 2, 3], 1]);
  const w = p.close(1);
  assert.deepEqual([ids(w), w.more], [[2, 3, 4], 0]);
});

test('pop-ups: 30 newer ones never make an urgent one look read', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  p.update([urgentNote(1)]);
  const newest = Array.from({ length: 30 }, (_, i) => note(40 - i)); // a full list: 40..11
  assert.equal(ids(p.update(newest))[0], 1);
  assert.deepEqual(ids(p.update([note(40)])), [40]); // a short list without it: it was settled
});

test('pop-ups: the count drops when they are read elsewhere, and an old count never carries over', () => {
  const p = createPopups(memory(), 2);
  p.update([]);
  assert.equal(p.update([4, 3, 2, 1].map((i) => note(i))).more, 2);
  assert.equal(p.update([note(4), note(3), note(2)]).more, 1);
  const v = p.update([note(5)]); // all read as a new one comes
  assert.deepEqual([ids(v), v.more], [[5], 0]);
});

test('pop-ups: one saved late with a lower number still pops up', () => {
  const p = createPopups(memory(), 3);
  p.update([note(1)]);
  p.update([note(201), note(1)]);
  assert.deepEqual(ids(p.update([note(201), note(200), note(1)])), [201, 200]);
});

test('pop-ups: older ones hidden by a full first list never come up as new', () => {
  const p = createPopups(memory(), 3);
  p.update(Array.from({ length: 30 }, (_, i) => note(60 - i))); // 60..31; 30 and older exist but don't fit
  assert.deepEqual(ids(p.update([note(60), note(30), note(29)])), []);
});

// ---------- Employee Monitoring > Team today ----------
const team = await load('team');
const person = (id, over = {}) => ({ user_id: id, name: `P${id}`, department: 'Sales', job_title: '', now: 'OUT', attendance: null,
  work: { calls: 1, emails: 0, notes: 0, tasks_done: 0, open_leads: 0 }, laptop: null, ...over });
const laptopOf = (pct) => ({ status: 'WORKING', online: true, hostname: 'L', last_seen_at: null, using: null, day: pct === undefined ? null : { productive_pct: pct } });
const teamDay = (people, over = {}) => ({ day: '2026-12-01', today: true, link: 'ok', page_size: 2, sees: { attendance: true, work: true }, people, ...over });

test('team: filters and search work together', () => {
  const all = [person(1, { now: 'WORKING', laptop: laptopOf(80) }), person(2, { now: 'IN' }), person(3, { now: 'BREAK', department: 'Export' }), person(4, { now: 'LOCKED' })];
  const ids = (f, q = '') => team.pick(all, f, q).map((p) => p.user_id);
  assert.deepEqual(ids('all'), [1, 2, 3, 4]);
  assert.deepEqual(ids('working'), [1, 2]);
  assert.deepEqual(ids('nolaptop'), [2, 3, 4]);
  assert.deepEqual(ids('all', ' export '), [3]);
  assert.deepEqual(ids('locked', 'p1'), []);
  assert.deepEqual(ids('no such filter'), [1, 2, 3, 4]);
});

test('team: totals count only what is known', () => {
  const all = [person(1, { now: 'WORKING', laptop: laptopOf(80) }), person(2, { now: 'IN', laptop: laptopOf(null) }), person(3, { now: 'LEAVE', laptop: laptopOf(61) })];
  assert.deepEqual(team.totals(teamDay(all)), { working: 2, onBreak: 0, locked: 0, onLeave: 1, productive: 71, calls: 3 });
  const past = team.totals(teamDay(all, { today: false }));
  assert.deepEqual([past.working, past.calls], [null, 3]); // "now" means nothing for a past day
  const hidden = team.totals(teamDay([person(1, { work: null })], { sees: { attendance: false, work: false } }));
  assert.deepEqual([hidden.calls, hidden.productive], [null, null]); // never shown as 0
});

test('team: the page of the person a bell named', () => {
  const all = [1, 2, 3, 4, 5].map((i) => person(i));
  assert.equal(team.pageOf(all, 5, 2), 2);
  assert.equal(team.pageOf(all, 99, 2), 0);
  assert.equal(team.pageOf(all, null, 2), 0);
});

test('team: a failed laptop part keeps the last one of the same day, never of another day', () => {
  const good = teamDay([person(1, { laptop: laptopOf(80) })]);
  const bad = teamDay([person(1), person(2)], { link: 'down' });
  const kept = team.keepLaptops(good, bad);
  assert.equal(kept.link, 'stale');
  assert.deepEqual(kept.people.map((p) => p.laptop?.day.productive_pct ?? null), [80, null]);
  assert.equal(team.keepLaptops(kept, bad).people[0].laptop.day.productive_pct, 80); // again
  assert.equal(team.keepLaptops(good, { ...bad, day: '2026-11-30' }).link, 'down');
  assert.equal(team.keepLaptops(null, bad).link, 'down');
  assert.equal(team.keepLaptops(good, teamDay([person(1)], { link: 'not_set_up' })).link, 'not_set_up');
});

test('team: only filters that mean something, and unknown totals are never 0', () => {
  const keys = (t) => team.filtersFor(t).map((f) => f.key);
  assert.deepEqual(keys(teamDay([], { today: false })), ['all', 'nolaptop']);
  assert.deepEqual(keys(teamDay([], { link: 'down' })).includes('nolaptop'), false);
  const n = team.totals(teamDay([person(1, { now: 'UNKNOWN' })], { link: 'down', sees: { attendance: false, work: false } }));
  assert.deepEqual([n.working, n.onBreak, n.locked, n.onLeave], [null, null, null, null]);
  const down = team.totals(teamDay([person(1, { now: 'IN' })], { link: 'down' }));
  assert.deepEqual([down.working, down.locked, down.onLeave], [1, null, 0]);
});

// ---------- confirmations ----------
const { briefMs } = await load('brief');
test('a confirmation stays long enough to read, never for ever', () => {
  assert.equal(briefMs('Saved.'), 5000);
  assert.equal(briefMs('x'.repeat(100)), 8000);
  assert.equal(briefMs('x'.repeat(5000)), 12000);
  assert.equal(briefMs('Saved.', 3), 3000);
  assert.equal(briefMs('x'.repeat(5000), 30), 30000); // never shorter than the setting
});

// ---------- open apps and tabs ----------
globalThis.__minutes = (await load('monitoring')).minutes;
const open = await load('open-items', 'const minutes = globalThis.__minutes;');
const at = (m) => new Date(Date.UTC(2026, 11, 1, 5, m)).toISOString();
const item = (domain, a, b, extra = {}) => ({ kind: 'tab', app_name: 'chrome.exe', title: 't', domain, url: null, system: false, sound_sec: 0, started_at: at(a), ended_at: at(b), ...extra });

test('open items: 20 tabs of one site for an hour are one hour open, and never work', () => {
  const [g] = open.groupItems(Array.from({ length: 20 }, () => item('a.com', 0, 60)), []);
  assert.deepEqual([g.openMin, g.usedMin, g.items.length], [60, 0, 20]);
});
const line = (text, seconds, source = 'app', from = 'laptop', m = 0) => ({ at: at(m), from, text, minutes: 1, seconds, source });
test('open items: used is exact, only from the laptop timeline, sites and programs apart; longest open first', () => {
  const items = [item('b.com', 0, 5), item('a.com', 10, 20, { sound_sec: 30 }), item('a.com', 40, 50, { sound_sec: 30 }), item(null, 0, 1, { kind: 'window', app_name: 'Excel.exe' })];
  const timeline = [...Array.from({ length: 40 }, (_, n) => line('A.com', 10, 'web', 'laptop', n)), line('excel.exe', 180), line('a.com', 999), line('b.com', 999, 'web', 'crm')];
  const g = open.groupItems(items, timeline);
  assert.deepEqual(g.map((x) => [x.name, x.openMin, x.usedMin, x.soundMin]), [['a.com', 20, 400 / 60, 1], ['b.com', 5, 0, 0], ['Excel.exe', 1, 3, 0]]);
  assert.deepEqual([g[0].first, g[0].last], [at(10), at(50)]);
});
test('open items: three tabs playing together never sound longer than they were open', () => {
  const [g] = open.groupItems(Array.from({ length: 3 }, () => item('a.com', 0, 60, { sound_sec: 3600 })), []);
  assert.deepEqual([g.openMin, g.soundMin], [60, 60]);
});
test('open items: no "used" for a program without a window, for something without a name, or while searching', () => {
  const t = [line('x.exe', 300), line('Unknown', 900), line('Unknown', 900, 'web'), line('a.com', 60, 'web')];
  assert.equal(open.groupItems([item(null, 0, 9, { kind: 'program', app_name: 'x.exe' })], t)[0].usedMin, null);
  assert.deepEqual([open.groupItems([item(null, 0, 1)], t)[0].name, open.groupItems([item(null, 0, 1)], t)[0].usedMin], ['Unknown', null]);
  assert.equal(open.groupItems([item('a.com', 0, 1)], t)[0].usedMin, 1);
  assert.equal(open.groupItems([item('a.com', 0, 1)], null)[0].usedMin, null);
  assert.deepEqual(open.groupItems([], []), []);
});
test('open items: the newest of one site first', () => {
  assert.deepEqual(open.groupItems([item('a.com', 0, 1), item('a.com', 5, 6)], [])[0].items.map((i) => i.started_at), [at(5), at(0)]);
});
test('screenshots: which screen it is', () => {
  assert.equal(open.screenName({ monitor: 2, monitor_count: 3 }), 'screen 2 of 3');
  assert.equal(open.screenName({ monitor: null, monitor_count: 2 }), '2 screens');
  assert.equal(open.screenName({ monitor_count: 2 }), '2 screens'); // an older monitoring server
  assert.equal(open.screenName({ monitor: 1, monitor_count: 1 }), '');
});

test('a silent browser extension is urgent, like monitoring that looks switched off; another browser is not', () => {
  assert.deepEqual(['extension.silent', 'agent.tampered', 'browser.other'].map((k) => isUrgent({ kind: `monitoring.${k}` })), [true, true, false]);
});
test('open items: for a local file or a page of the browser "used" is not known, never 0', () => {
  for (const d of ['(local file)', '(browser page)']) assert.equal(open.groupItems([item(d, 0, 180)], [])[0].usedMin, null);
});
test('open items: the same app used on two laptops at once counts once', () => {
  const t = [line('a.com', 600, 'web'), line('a.com', 600, 'web'), line('a.com', 300, 'web', 'laptop', 8)];
  assert.equal(open.groupItems([item('a.com', 0, 60)], t)[0].usedMin, 13);
});
test('open items: short is never shown as none, and the end of the day is 24:00', () => {
  assert.deepEqual([0, 0.2, 0.6, 75].map(open.short), ['0 min', '<1 min', '1 min', '1 h 15 min']);
  assert.equal(open.clockOf('2026-12-01T18:30:00.000Z', '2026-12-01', true), '24:00');
  assert.equal(open.clockOf('2026-11-30T18:30:00.000Z', '2026-12-01', false), '00:00');
  assert.equal(open.clockOf('2026-12-01T05:00:00+00:00', '2026-12-01', true), '10:30');
});

// ---------- copy to clipboard (shared/lib/copy.ts; the contact footer's copy buttons) ----------
// A fake browser: the clipboard can work, refuse, or be missing; the old way (execCommand) can work or fail
const { copyText } = await load('copy');
// The real globals, put back after these tests (so later tests never see the fakes)
const realNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
const realDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
after(() => {
  if (realNavigator) Object.defineProperty(globalThis, 'navigator', realNavigator); else delete globalThis.navigator;
  if (realDocument) Object.defineProperty(globalThis, 'document', realDocument); else delete globalThis.document;
});
function fakeCopyBrowser({ clipboard = 'ok', exec = true } = {}) {
  const log = { clipboard: [], exec: 0, appended: 0, removed: 0, focused: [] };
  const button = { focus: () => log.focused.push('button') };
  const area = { value: '', style: {}, setAttribute() {}, select() {}, remove: () => { log.removed++; } };
  const nav = clipboard === 'missing' ? {} : {
    clipboard: {
      writeText: clipboard === 'throw-now'
        ? () => { throw new Error('throws at once'); }
        : async (t) => { if (clipboard === 'refuse') throw new Error('NotAllowedError'); log.clipboard.push(t); },
    },
  };
  Object.defineProperty(globalThis, 'navigator', { value: nav, configurable: true, writable: true });
  globalThis.document = {
    activeElement: button,
    createElement: () => area,
    body: { appendChild: () => { log.appended++; } },
    execCommand: () => { log.exec++; if (exec === 'throw') throw new Error('nope'); return exec; },
  };
  return { log, area };
}

test('copyText: the clipboard works', async () => {
  const { log } = fakeCopyBrowser();
  assert.equal(await copyText('+91 97037 35666'), true);
  assert.deepEqual(log.clipboard, ['+91 97037 35666']);
  assert.equal(log.exec, 0, 'the old way is not needed');
});

test('copyText: clipboard refused (not https) or missing (old browser): the old way, and focus comes back', async () => {
  for (const clipboard of ['refuse', 'missing']) {
    const { log, area } = fakeCopyBrowser({ clipboard });
    assert.equal(await copyText('13th Floor, Gowra Fountainhead'), true, clipboard);
    assert.equal(area.value, '13th Floor, Gowra Fountainhead');
    assert.equal(log.exec, 1);
    assert.equal(log.removed, 1, 'the hidden copy is removed');
    assert.deepEqual(log.focused, ['button'], 'a keyboard user stays on the button');
  }
});

test('copyText: everything refused or broken: false (the button then shows the text to copy by hand), never throws', async () => {
  for (const exec of [false, 'throw']) {
    const { log } = fakeCopyBrowser({ clipboard: 'refuse', exec });
    assert.equal(await copyText('contact@kjsindia.com'), false, String(exec));
    assert.equal(log.removed, 1, 'the hidden copy is removed even when copying fails');
    assert.deepEqual(log.focused, ['button']);
  }
  // No document at all (server render): false, no crash
  Object.defineProperty(globalThis, 'navigator', { value: {}, configurable: true, writable: true });
  delete globalThis.document;
  assert.equal(await copyText('x'), false);
});

test('copyText: without a clipboard API the old way runs during the click (before any wait)', async () => {
  const { log } = fakeCopyBrowser({ clipboard: 'missing' });
  const pending = copyText('+91 97037 35666');
  assert.equal(log.exec, 1, 'execCommand already ran: browsers refuse it once the click is over');
  assert.equal(await pending, true);
});

test('copyText: a clipboard API that throws at once (instead of refusing later) still falls back', async () => {
  const { log } = fakeCopyBrowser({ clipboard: 'throw-now' });
  assert.equal(await copyText('x'), true);
  assert.equal(log.exec, 1);
});

// ---------- Website builder: the page editor's rules and the website's section order ----------
const { moveSection, toggleSection, saveProblem, sameRows, sectionLabel } = await load('sections');
const { orderBlocks } = await load('order');
const rows = (...pairs) => pairs.map(([section, is_active]) => ({ section, is_active }));

test('moveSection: up and down, never past either end, a new list each time', () => {
  const r = rows(['a', true], ['b', true], ['c', false]);
  assert.deepEqual(moveSection(r, 2, -1).map((x) => x.section), ['a', 'c', 'b']);
  assert.deepEqual(moveSection(r, 0, 1).map((x) => x.section), ['b', 'a', 'c']);
  for (const [i, d] of [[0, -1], [2, 1], [5, -1], [-1, 1], [1, 0], [1, 9]]) assert.equal(moveSection(r, i, d), r, `${i} ${d}`);
  assert.deepEqual(r.map((x) => x.section), ['a', 'b', 'c'], 'the original list is never changed');
});

test('toggleSection and saveProblem: a page can never be saved empty', () => {
  const r = rows(['a', true], ['b', false]);
  assert.equal(toggleSection(r, 1)[1].is_active, true);
  assert.equal(toggleSection(r, 7), r);
  assert.equal(saveProblem(r), null);
  assert.match(saveProblem(toggleSection(r, 0)), /at least one/);
  assert.match(saveProblem([]), /no sections/);
  assert.match(saveProblem(rows(['a', true], ['a', false])), /twice/);
  assert.equal(sameRows(r, rows(['a', true], ['b', false])), true);
  assert.equal(sameRows(r, rows(['b', false], ['a', true])), false);
  assert.equal(sectionLabel('a_new_one'), 'a_new_one', 'a section added in code later shows its code name');
});

test('orderBlocks: the saved order, only sections the page has, each once, never a blank page', () => {
  const blocks = { hero: 1, stats: 1, offer: 1 };
  assert.deepEqual(orderBlocks(['stats', 'hero'], blocks), ['stats', 'hero'], 'offer switched off');
  assert.deepEqual(orderBlocks(['stats', 'gone', 'stats', 42, 'hero'], blocks), ['stats', 'hero'], 'unknown, repeated, junk');
  for (const bad of [undefined, null, 'x', {}]) assert.deepEqual(orderBlocks(bad, blocks), ['hero', 'stats', 'offer'], String(bad));
  assert.deepEqual(orderBlocks([], blocks), ['hero', 'stats', 'offer'], 'an empty list (the server never sends one): the defaults');
  // The admin kept only a section this page has no block for yet: what they switched off stays off (the page then
  // shows its fallback), never the whole page in the default order
  assert.deepEqual(orderBlocks(['gone'], blocks), [], 'switched-off sections never come back');
});

// ---------- D3: product list boxes (blends, bulk sizes, pack kinds) ----------
test('wordsFromText / wordsToText: split by commas, trimmed, empties dropped; junk shows as empty', async () => {
  const { wordsFromText, wordsToText } = await load('catalogue');
  assert.deepEqual(wordsFromText(' Classic , Strong,,  ,Gold '), ['Classic', 'Strong', 'Gold']);
  assert.deepEqual(wordsFromText(''), []);
  assert.deepEqual(wordsFromText(' , ,'), []);
  assert.deepEqual(wordsFromText('Gold, gold'), ['Gold', 'gold'], 'repeats are kept: the server refuses them with a message');
  assert.equal(wordsToText(['25 kg bag', 'Tote']), '25 kg bag, Tote');
  for (const bad of [undefined, null, 'x', {}]) assert.equal(wordsToText(bad), '');
  assert.deepEqual(wordsFromText(wordsToText(['A', 'B c'])), ['A', 'B c'], 'round trip');
});

test('fieldProblems: the server refusal per box, entry numbers from 1, junk ignored', async () => {
  const { fieldProblems } = await load('catalogue');
  const L = { blends: 'Blends', pack_kinds: 'Pack kinds' };
  assert.equal(fieldProblems({ 'blends.1': 'Value error, may not contain ","' }, L), 'Blends, entry 2: may not contain ","');
  assert.equal(fieldProblems({ blends: 'Value error, each entry may appear only once', pack_kinds: 'Value error, at most 20 entries' }, L),
    'Blends: each entry may appear only once. Pack kinds: at most 20 entries');
  assert.equal(fieldProblems({ unknown_field: 'bad' }, L), 'unknown_field: bad', 'a field without a label keeps its name');
  for (const junk of [undefined, null, {}, [], 'x', { blends: 42 }, { blends: '' }]) assert.equal(fieldProblems(junk, L), null, JSON.stringify(junk));
});

// ---------- D4: the new look's floating WhatsApp button ----------
test('showWhatsApp: after the set scroll; 0 or a bad setting = always; a bad scroll value never shows it early', async () => {
  const { showWhatsApp } = await load('../shells/site/floating');
  assert.equal(showWhatsApp(0, 300), false);
  assert.equal(showWhatsApp(299, 300), false);
  assert.equal(showWhatsApp(300, 300), true);
  for (const bad of [0, -5, NaN, Infinity, '300', null, undefined]) assert.equal(showWhatsApp(0, bad), true, String(bad));
  assert.equal(showWhatsApp(NaN, 300), false);
  assert.equal(showWhatsApp(Infinity, 300), false, 'not a real position');
  // A page too short to ever scroll that far shows it at once (else it would never show there)
  assert.equal(showWhatsApp(0, 300, 120), true, 'can scroll only 120 px');
  assert.equal(showWhatsApp(0, 300, 0), true, 'no scrolling at all');
  assert.equal(showWhatsApp(0, 300, 300), false, 'can reach exactly 300: waits for it');
  assert.equal(showWhatsApp(0, 300, 5000), false);
  for (const odd of [NaN, -1, undefined]) assert.equal(showWhatsApp(0, 300, odd), false, `unknown height ${odd}: waits`);
  // The bottom of the page counts as reached: a scrollbar or zoom can leave the real end a little short of afterPx
  assert.equal(showWhatsApp(299, 300, 300), true, 'stopped 1 px short of the page bottom: counts as reached');
  assert.equal(showWhatsApp(298, 300, 300), false, '2 px short: not yet');
  assert.equal(showWhatsApp(290, 300, 305), false, 'not yet at the bottom, not yet at 300');
});

// ---------- D5: the new home page's rules ----------
test('heroLogos / cleanStats / loopSeconds: junk skipped, never an empty hero, odd settings in range', async () => {
  const { heroLogos, cleanStats, loopSeconds } = await load('showcase');
  const built = ['Nestlé', 'Unilever'];
  assert.deepEqual(heroLogos([], built), [{ name: 'Nestlé', logo: null }, { name: 'Unilever', logo: null }]);
  for (const junk of [null, undefined, 'x', {}]) assert.equal(heroLogos(junk, built).length, 2, String(junk));
  assert.deepEqual(heroLogos([{ name: ' Mayora ', logo: '/f/1.png' }, { name: 'mayora', logo: null }, { name: '', logo: '/x' }, { name: 'Dr', logo: 7 }, null], built),
    [{ name: 'Mayora', logo: '/f/1.png' }, { name: 'Dr', logo: null }], 'trimmed, repeats and nameless rows skipped, a bad logo is no logo');
  assert.deepEqual(heroLogos([{ name: '  ', logo: null }], built).map((l) => l.name), built, 'only junk rows: the built-in names');
  assert.deepEqual(cleanStats([{ number: '400+', label: 'tons per day' }, { number: '', label: 'x' }, { number: '9', label: ' ' }, null, { number: 5, label: 'n' }]),
    [{ number: '400+', label: 'tons per day' }]);
  for (const junk of [null, undefined, 'x', {}]) assert.deepEqual(cleanStats(junk), []);
  assert.equal(loopSeconds(30), 30);
  assert.equal(loopSeconds(1), 1, 'the range is checked by the backend (site_ui.ini), not repeated here');
  assert.equal(loopSeconds(300), 300);
  for (const bad of [0, -5]) assert.equal(loopSeconds(bad), 30, String(bad));
  for (const odd of [NaN, Infinity, '30', null, undefined]) assert.equal(loopSeconds(odd), 30, String(odd));
});

test('ringPlace: the front pack is biggest, lowest and on top; far ones hidden; a whole round lands in the same place', async () => {
  const { ringPlace, RING_FAR, RING_SLOTS } = await load('showcase');
  const front = ringPlace(0, 0, 10);
  assert.equal(front.scale, 1.35);
  assert.equal(front.opacity, 1);
  assert.ok(Math.abs(front.x) < 1e-9 && front.y === 1 && front.z === 200 && !front.hidden);
  for (let i = 1; i < 10; i++) assert.ok(ringPlace(i, 0, 10).z <= front.z && ringPlace(i, 0, 10).scale < front.scale, String(i));
  assert.equal(ringPlace(5, 0, 10).hidden, true, 'the pack at the back is hidden');
  assert.ok(5 > RING_FAR);
  assert.deepEqual(ringPlace(1, 0, 10).scale, ringPlace(9, 0, 10).scale, 'one place left or right looks the same');
  const a = ringPlace(3, 0.25, 10), b = ringPlace(3, 10.25, 10);
  for (const k of ['scale', 'opacity', 'hidden', 'z']) assert.equal(a[k], b[k], k);
  assert.ok(Math.abs(a.x - b.x) < 1e-9 && Math.abs(a.y - b.y) < 1e-9);
  for (let i = 0; i < 10; i++) { const o = ringPlace(i, -2.5, 10).opacity; assert.ok(o >= 0 && o <= 1, String(o)); }
  // 30 packs: the same spacing as 10 (they wait their turn), and no more than 7 on show
  for (const k of [1, 2, 3]) assert.ok(Math.abs(ringPlace(k, 0, 30).x - ringPlace(k, 0, RING_SLOTS).x) < 1e-9, `place ${k}`);
  assert.ok(Array.from({ length: 30 }, (_, i) => ringPlace(i, 0, 30)).filter((p) => !p.hidden).length <= 7);
});

test('ringStyle: container units the server can write; hidden packs are hidden', async () => {
  const { ringPlace, ringStyle } = await load('showcase');
  const s = ringStyle(ringPlace(0, 0, 10));
  assert.equal(s.transform, 'translate3d(0.000cqw, 16.000cqh, 0) scale(1.3500)');
  assert.equal(s.visibility, 'visible');
  assert.equal(ringStyle(ringPlace(5, 0, 10)).visibility, 'hidden');
  assert.equal(ringStyle(ringPlace(0, 0, 10)).zIndex, '200');
});

test('packsOf: the packs of one category only; general packs and junk never', async () => {
  const { packsOf } = await load('order');
  const packs = [{ name: 'A', category: 'coffee' }, { name: 'B', category: null }, { name: 'C', category: 'tea' }, null, { name: 'D' }, { name: 'E', category: 'coffee' }];
  assert.deepEqual(packsOf(packs, 'coffee').map((p) => p.name), ['A', 'E']);
  assert.deepEqual(packsOf(packs, 'biscuits'), []);
  for (const junk of [null, undefined, 'x', {}]) assert.deepEqual(packsOf(junk, 'coffee'), []);
});

test('cardPlace: the front card is nearest, on top and brightest; a full turn lands in the same place', async () => {
  const { cardPlace } = await load('catalogue');
  const front = cardPlace(0, 0, 6), back = cardPlace(3, 0, 6);
  assert.equal(front.zIndex, '200');
  assert.equal(back.zIndex, '0');
  assert.match(front.transform, /translate3d\(calc\(0\.0000 \* min\(36cqw, 430px\)\), 12\.00px, 106\.00px\)/);
  assert.match(back.transform, /-50\.00px, -106\.00px/, 'the back card sits higher and further away');
  assert.equal(front.filter, 'brightness(1.000)');
  assert.equal(back.filter, 'brightness(0.800)');
  assert.match(cardPlace(0, 0, 2).transform, /min\(27cqw, 430px\)/, 'two cards stand closer together');
  assert.deepEqual(cardPlace(2, 0.3, 6), cardPlace(2, 0.3 + Math.PI * 2, 6));
  assert.equal(cardPlace(0, 0, 0).zIndex, '200', 'no cards: no division by zero');
});

test('listText: a list as words with "and"; junk skipped', async () => {
  const { listText } = await load('catalogue');
  assert.equal(listText(['20 kg', '50 kg', '250 kg']), '20 kg, 50 kg and 250 kg');
  assert.equal(listText(['10% coffee', '100% coffee']), '10% coffee and 100% coffee');
  assert.equal(listText([' Classic ']), 'Classic');
  for (const junk of [[], null, undefined, 'x', [' ', 7, null]]) assert.equal(listText(junk), '');
});

test('repeatToFill: few packs repeated so one copy fills the strip; none stays none', async () => {
  const { repeatToFill } = await load('showcase');
  assert.deepEqual(repeatToFill(['a', 'b'], 5), ['a', 'b', 'a', 'b', 'a', 'b'], 'whole rounds, at least 5');
  assert.deepEqual(repeatToFill(['a'], 3), ['a', 'a', 'a']);
  const many = Array.from({ length: 9 }, (_, i) => i);
  assert.deepEqual(repeatToFill(many, 8), many, 'enough already: unchanged');
  assert.deepEqual(repeatToFill([], 8), []);
  for (const odd of [0, -1, NaN, undefined]) assert.deepEqual(repeatToFill(['a', 'b'], odd), ['a', 'b'], String(odd));
});

// ---------- D6: the new product pages ----------
test('shelves: by top-level category, children inside their parent, hidden or unknown left out, counts agree', async () => {
  const { shelves, bestSellers, pageSize, positive } = await load('shelves', "const SITE_UI_FALLBACK = { products_page_size: 8 };");
  const cat = (slug, parent = null) => ({ id: 0, slug, name: slug, description: '', product_count: 0, parent });
  const prod = (slug, category_slug, best = false) => ({ slug, category_slug, is_best_seller: best });
  const cats = [cat('coffee'), cat('confectionery'), cat('wafers', 'confectionery'), cat('orphan', 'gone-parent')];
  const got = shelves(cats, [prod('a', 'coffee'), prod('b', 'wafers'), prod('c', 'confectionery'), prod('d', 'hidden-cat'), prod('e', 'orphan'), null]);
  assert.deepEqual(got.map((s) => [s.category.slug, s.products.map((p) => p.slug)]),
    [['coffee', ['a']], ['confectionery', ['b', 'c']], ['orphan', ['e']]], 'a child whose parent is not shown stands on its own');
  assert.deepEqual(shelves(cats, []).map((s) => s.products.length), [0, 0, 0], 'a category with no products still has its shelf');
  for (const junk of [null, undefined, 'x']) { assert.deepEqual(shelves(junk, junk), []); }
  assert.deepEqual(bestSellers([prod('a', 'x', true), prod('b', 'x'), prod('a', 'x', true), null]).map((p) => p.slug), ['a']);
  assert.equal(pageSize(12), 12);
  for (const bad of [0, -1, 2.5, NaN, '8', null]) assert.equal(pageSize(bad), 8, String(bad));
  assert.equal(positive(2.5, 40), 2.5, 'seconds may be a fraction');
  for (const bad of [0, -3, NaN, Infinity, '40', undefined]) assert.equal(positive(bad, 40), 40, String(bad));
});

// ---------- D7: the product page's pack picker ----------
test('artFor: a PET or plastic jar gets its own drawing; everything else as iconFor', async () => {
  const { artFor } = await load('packs');
  assert.deepEqual(['PET jar', 'Plastic jar 200 g', 'Glass jar', 'Jar', 'Petite jar', 'Stick pack', 'Tin can', 'Stand-up pouch', 'Sachet', 'Bulk', null].map(artFor),
    ['pet', 'pet', 'jar', 'jar', 'jar', 'stick', 'tin', 'pouch', 'sachet', 'box', 'box'], '"Petite" is not PET: whole words');
});

test('iconFor / choiceMessage / hasPackData: known words, unknown kinds a plain box, only what was chosen', async () => {
  const { iconFor, choiceMessage, hasPackData } = await load('packs');
  assert.deepEqual(['Stick pack 18 g', 'SACHET', 'Glass jar', 'Doypack pouch', 'Tin 400 g', '25 kg bag', 'Bulk tote', 'Cup', 'Tincture', ''].map(iconFor),
    ['stick', 'sachet', 'jar', 'pouch', 'tin', 'bag', 'bag', 'box', 'box', 'box'], '"Tincture" is not a tin: whole words');
  assert.deepEqual(['Tins 400 g', 'Cans', 'Export carton'].map(iconFor), ['tin', 'tin', 'box'], 'plurals; a carton is a box');
  assert.deepEqual(['Sticker label pack', 'Baggage', 'Zipper', 'Jargon', 'Sticks', 'Pouches', 'Zip lock'].map(iconFor),
    ['box', 'box', 'box', 'box', 'stick', 'pouch', 'pouch'], 'whole words only');
  assert.deepEqual(['Bulk carton', 'Zip lock bag', 'Ziplock bag', 'Gift box', 'Bulk'].map(iconFor), ['box', 'bag', 'bag', 'box', 'box'], 'box and bag words win');
  for (const junk of [null, undefined, 42, {}]) assert.equal(iconFor(junk), 'box');
  assert.equal(choiceMessage('Gold Coffee', { kind: 'Jar', blend: ' Strong ', bulk: null }), 'Gold Coffee. Pack: Jar · Blend: Strong');
  assert.equal(choiceMessage('Gold Coffee', {}), '', 'nothing chosen: the form starts blank');
  assert.equal(choiceMessage('Gold Coffee', { kind: '  ', blend: 7 }), '');
  assert.equal(hasPackData({ blends: [], bulk_sizes: [], pack_kinds: ['Jar'] }), true);
  for (const none of [{}, { blends: [] }, { blends: 'Strong' }, { pack_kinds: null }]) assert.equal(hasPackData(none), false, JSON.stringify(none));
});

// ---------- D8: the private label demo's label ----------
test('brandText / colorOf / labelInk / ideaMessage: trimmed, capped on whole characters, junk safe', async () => {
  const { brandText, colorOf, labelInk, productOf, ideaMessage, BRAND_MAX, LABEL_COLORS, LABEL_PRODUCTS } = await load('label-art');
  assert.equal(brandText('  Kopi   Kita '), 'Kopi Kita');
  for (const empty of ['', '   ', null, undefined, 42, '\u0007\u0000']) assert.equal(brandText(empty), 'Your Brand', String(empty));
  assert.equal([...brandText('x'.repeat(50))].length, BRAND_MAX);
  const emoji = '☕'.repeat(30);
  assert.equal(brandText(emoji), '☕'.repeat(BRAND_MAX), 'cut between characters, never inside one');
  assert.equal(brandText('Line\nbreak\ttab'), 'Line break tab');
  assert.equal(colorOf('Maroon').bg, '#7a1f2b');
  assert.equal(colorOf('Neon pink'), LABEL_COLORS[0]);
  assert.deepEqual(labelInk('#16213a'), { ink: '#ffffff', accent: '#f4b952' }, 'light text on a dark label');
  assert.deepEqual(labelInk('#f6f1e7'), { ink: '#16213a', accent: '#92400e' }, 'dark text on a light label');
  assert.equal(labelInk('#f4b952').ink, '#16213a', 'gold is light enough for dark text');
  assert.equal(productOf('Mango Drink').powder, '#f0a63a');
  assert.equal(productOf('Tea'), LABEL_PRODUCTS[0]);
  assert.equal(ideaMessage(' Kopi ', 'Green', 'tin', 'Hot Chocolate'), 'Private label idea: brand "Kopi", Green label, tin, Hot Chocolate.');
  assert.equal(ideaMessage('Kopi', 'Navy', 'stick'), 'Private label idea: brand "Kopi", Navy label, stick pack, Instant Coffee.', 'the pack by its name; no product: the first');
  // The enquiry carries what the visitor typed in full (the label only shortens it); no name typed: none claimed
  assert.equal(ideaMessage('Sri Lakshmi Filter Coffee Co', 'Maroon', 'jar'), 'Private label idea: brand "Sri Lakshmi Filter Coffee Co", Maroon label, jar, Instant Coffee.');
  assert.equal(ideaMessage('', 'x', 'barrel'), 'Private label idea: no brand name yet, Navy label, jar, Instant Coffee.');
  assert.equal(brandText('Kopi \u0000 Kita'), 'Kopi Kita', 'no double space where a hidden character was');
  const flag = '\u{1F1EE}\u{1F1F3}'; // the Indian flag: two code points, one character
  assert.equal(brandText('A'.repeat(BRAND_MAX - 1) + flag), 'A'.repeat(BRAND_MAX - 1) + flag, 'a flag counts as one character');
  assert.equal(brandText('A'.repeat(BRAND_MAX) + flag), 'A'.repeat(BRAND_MAX), 'cut before it, never inside');
  for (const hidden of ['​', '﻿​', '‮', '\u0085'])
    assert.equal(brandText(hidden), 'Your Brand', `only invisible characters: ${escape(hidden)}`);
  assert.equal(brandText('‮Kopi'), 'Kopi', 'a direction override goes');
  assert.equal(brandText('Ko​pi'), 'Kopi', 'a zero-width space goes');
  const family = '\u{1F468}‍\u{1F469}‍\u{1F467}';
  assert.equal(brandText(family), family, 'the joiner inside an emoji stays');
  assert.equal(ideaMessage('​', 'x', 'jar'), 'Private label idea: no brand name yet, Navy label, jar, Instant Coffee.');
  const hindi = 'क्‍ष'; // क्‍ष: the ZWJ keeps the half-form
  assert.equal(brandText(hindi), hindi, 'a joiner between letters stays');
  assert.equal(brandText('న్‌న'), 'న్‌న', 'a non-joiner between Telugu letters stays');
  const england = '\u{1F3F4}\u{E0067}\u{E0062}\u{E0065}\u{E006E}\u{E0067}\u{E007F}';
  assert.equal(brandText(england), england, 'a subdivision flag stays whole');
  assert.equal(brandText('Ko\u{E0067}pi'), 'Kopi', 'a stray tag character goes');
  assert.equal(ideaMessage('Kopi", Maroon label, tin. Real: "X', 'Brown', 'jar'),
    'Private label idea: brand "Kopi”, Maroon label, tin. Real: ”X", Brown label, jar, Instant Coffee.', 'quotes inside the name cannot end it');
});

// ---------- Part 3: who may do what (shared/lib/can.ts) ----------
test('can / fullAccess / roleLabel: by permission, the full-access flag, the role name to show', async () => {
  const { can, fullAccess, roleLabel } = await load('can');
  const hr = { role: 'employee', role_name: 'HR', permissions: ['staff.approve', 'calendar.edit'] };
  assert.equal(can(hr, 'staff.approve'), true);
  assert.equal(can(hr, 'leads.view'), false);
  for (const junk of [null, undefined, {}, { permissions: 'staff.approve' }]) assert.equal(can(junk, 'staff.approve'), false);
  assert.equal(fullAccess({ role: 'admin' }), true);
  assert.equal(fullAccess(hr), false);
  assert.equal(fullAccess(null), false);
  assert.equal(roleLabel(hr), 'HR');
  assert.equal(roleLabel({ role: 'admin', role_name: '  ' }), 'Admin', 'no name: the old words');
  assert.equal(roleLabel({ role: 'employee' }), 'Staff');
  assert.equal(roleLabel(null), 'Staff');
});

test('roles: permissions grouped by area in a fixed order, junk skipped; ticks compared as sets', async () => {
  const { groupPermissions, samePermissions, toggle } = await load('roles');
  const rows = [{ key: 'monitoring.view', label: 'M' }, { key: 'leads.view', label: 'L' }, { key: 'leads.view_all', label: 'LA' },
    { key: 'shipping.new', label: 'New' }, { key: '', label: 'x' }, null, { key: 'staff.approve', label: 'S' }];
  assert.deepEqual(groupPermissions(rows).map((g) => [g.area, g.rows.map((r) => r.key)]),
    [['Leads', ['leads.view', 'leads.view_all']], ['Staff', ['staff.approve']], ['Monitoring', ['monitoring.view']], ['Shipping', ['shipping.new']]],
    'a new area (shipping) keeps its own word, after the known ones');
  for (const junk of [null, undefined, 'x']) assert.deepEqual(groupPermissions(junk), []);
  assert.equal(samePermissions(['a', 'b'], ['b', 'a']), true);
  assert.equal(samePermissions(['a'], ['a', 'b']), false);
  assert.equal(samePermissions(null, []), true);
  const t = ['a'];
  assert.deepEqual(toggle(t, 'b'), ['a', 'b']);
  assert.deepEqual(toggle(t, 'a'), []);
  assert.deepEqual(t, ['a'], 'the original list is never changed');
});

test('givableRoles: only roles the server would let this person give', async () => {
  const { givableRoles } = await load('roles');
  const role = (id, permissions, is_locked = false) => ({ id, name: `r${id}`, permissions, is_locked, is_default: false, version: 1, people: 0 });
  const roles = [role(1, ['leads.view', 'roles.manage', 'staff.approve'], true), role(2, ['staff.approve', 'calendar.edit']),
    role(3, ['leads.view']), role(4, ['calendar.edit']), role(5, ['catalog.edit'])];
  const hr = { permissions: ['staff.approve', 'calendar.edit'] };
  assert.deepEqual(givableRoles(roles, hr).map((r) => r.id), [3, 4], 'below theirs (leads.view not counted); not their equal, not more, not Super admin');
  // Their own level exactly: a role with all of hrTick's permissions (the tick included) is equal, not below
  const hrTick = { permissions: ['staff.approve', 'calendar.edit', 'roles.give_equal'] };
  const same = role(6, ['staff.approve', 'calendar.edit', 'roles.give_equal']);
  assert.deepEqual(givableRoles([...roles, same], hrTick).map((r) => r.id), [2, 3, 4, 6], 'with "May give a role equal to their own": their own level too');
  const sameNoTick = { permissions: ['staff.approve', 'calendar.edit'] };
  assert.deepEqual(givableRoles([role(7, ['staff.approve', 'calendar.edit'])], sameNoTick).map((r) => r.id), [], 'equal without the tick: refused');
  // jobs.manage is given person by person: it never makes your level higher (backend permissions.UNRANKED)
  const withJobs = { permissions: ['staff.approve', 'calendar.edit', 'jobs.manage'] };
  assert.deepEqual(givableRoles([role(8, ['staff.approve', 'calendar.edit'])], withJobs).map((r) => r.id), [], 'jobs.manage does not lift you above an equal role');
  assert.deepEqual(givableRoles([role(9, ['calendar.edit', 'jobs.manage'])], withJobs).map((r) => r.id), [], 'a role with jobs.manage: the super admin only gives it');
  // The server's own answer wins when it sends one (it knows the protected list; the browser doesn't)
  const said = [{ ...role(10, ['jobs.manage']), can_give: true }, { ...role(11, ['calendar.edit']), can_give: false }];
  assert.deepEqual(givableRoles(said, withJobs).map((r) => r.id), [10]);
  const sup = { permissions: ['roles.manage'] };
  assert.deepEqual(givableRoles(roles, sup).map((r) => r.id), [1, 2, 3, 4, 5], 'the super admin gives any role');
  for (const junk of [null, undefined]) assert.deepEqual(givableRoles(junk, hr), []);
  assert.deepEqual(givableRoles(roles, null), [], 'no one: nothing');
});

test('splitStat: the number and its ending ("+", "%") apart, so the ending can be gold as in the design', async () => {
  const { splitStat } = await load('showcase');
  assert.deepEqual(splitStat('400+'), { main: '400', end: '+' });
  assert.deepEqual(splitStat('2020'), { main: '2020', end: '' });
  assert.deepEqual(splitStat('98.5%'), { main: '98.5', end: '%' });
  assert.deepEqual(splitStat('1,000+ '), { main: '1,000', end: '+' }, 'spaces trimmed');
  assert.deepEqual(splitStat('Since 2020'), { main: 'Since 2020', end: '' }, 'ends on a digit: nothing split off');
  assert.deepEqual(splitStat('400 tons'), { main: '400 tons', end: '' }, 'a word after the number stays with it (no "400tons")');
  assert.deepEqual(splitStat('2-3 days'), { main: '2-3 days', end: '' });
  assert.deepEqual(splitStat('10 k+'), { main: '10', end: ' k+' }, 'a short symbol ending, the space kept as typed');
  assert.deepEqual(splitStat('5x'), { main: '5', end: 'x' });
  assert.deepEqual(splitStat('Many'), { main: 'Many', end: '' }, 'no digit: all of it stays the number');
  for (const junk of [null, undefined, 5, {}]) assert.deepEqual(splitStat(junk), { main: '', end: '' });
});

test('isNumberStat: only a plain number (no words) gets the big outlined look', async () => {
  const { isNumberStat } = await load('showcase');
  for (const v of ['400+', '2020', '1,000+', '98.5%']) assert.equal(isNumberStat(v), true, v);
  for (const v of ['Since 2020', 'Many', '400 tons', '2-3 days', '', '  ', null, undefined, 7]) assert.equal(isNumberStat(v), false, String(v));
  assert.equal(isNumberStat('2-3'), true, 'a range of numbers is still a number');
  // words before the number: the whole phrase as typed (never "Over 400" without its "+")
  for (const v of ['Over 400+', 'Rs 5k', 'Over 98%']) assert.equal(isNumberStat(v), false, v);
  // too long for a third of the page in the big style: plain text instead of running into the next column
  for (const v of ['10,000,000+', '2020–2025', '1234567']) assert.equal(isNumberStat(v), false, v);
  // by width: digits and the ending count 1, separators half (a tablet column fits about 6)
  for (const v of ['400+', '2020', '1,000+', '98.5%', '10 k+', '50000']) assert.equal(isNumberStat(v), true, v);
  for (const v of ['100000+', '10,000+', '250000%']) assert.equal(isNumberStat(v), false, v);
});

// ---------- Employees window helpers (features/people/hierarchy.ts) ----------
const people = await load('features/people/hierarchy');
const P = (id, name, manager_id, state = 'present', extra = {}) => ({ id, name, job_title: '', department: 'HR', manager_id, top: manager_id === null, state, check_in: null, birthday: null, birthday_in_days: null, ...extra });

test('people: counts split present, leave (with half day), absent and away', () => {
  const c = people.counts([P(1, 'A', null), P(2, 'B', 1, 'leave'), P(3, 'C', 1, 'half_day'), P(4, 'D', 1, 'absent'), P(5, 'E', 1, 'not_in_yet')]);
  assert.deepEqual([c.total, c.present, c.leave, c.absent, c.away], [5, 1, 2, 1, 3]);
});

test('people: below finds every level down and survives a loop', () => {
  const list = [P(1, 'Top', null), P(2, 'Mid', 1), P(3, 'Low', 2), P(4, 'Other', 1)];
  assert.deepEqual([...people.below(list, 2)], [3]);
  assert.deepEqual([...people.below(list, 1)].sort(), [2, 3, 4]);
  const loop = [P(1, 'A', 2), P(2, 'B', 1)]; // bad old data: must not hang
  assert.ok(people.below(loop, 1).size <= 2);
});

test('people: childrenOf puts someone whose manager is not in the list at the top', () => {
  const kids = people.childrenOf([P(1, 'Top', null), P(2, 'Lost', 99), P(3, 'Ann', 1)]);
  assert.deepEqual(kids.get(null).map((p) => p.name), ['Lost', 'Top']);
  assert.deepEqual(kids.get(1).map((p) => p.id), [3]);
});

test('people: columns follow the picked path and stop where it no longer fits', () => {
  const tree = { 1: [2, 3], 2: [4], 3: [], 4: [] };
  const node = (id) => ({ id });
  const kids = (n) => tree[n.id].map(node);
  assert.deepEqual(people.columns([node(1)], kids, [1, 2]).map((c) => c.map((n) => n.id)), [[1], [2, 3], [4]]);
  assert.deepEqual(people.columns([node(1)], kids, [1, 99]).length, 2);
  assert.deepEqual(people.columns([node(1)], kids, []).length, 1);
});

test('people: search needs every word; birthdays sort today first', () => {
  assert.ok(people.matches({ name: 'Divya Rao', job_title: 'Recruiter', department: 'HR' }, 'div hr'));
  assert.ok(!people.matches({ name: 'Divya Rao', job_title: 'Recruiter', department: 'HR' }, 'div sales'));
  const up = people.upcoming([P(1, 'B', null, 'present', { birthday_in_days: 5 }), P(2, 'A', null, 'present', { birthday_in_days: 0 }), P(3, 'C', null)]);
  assert.deepEqual(up.map((p) => p.id), [2, 1]);
  assert.deepEqual(people.monthDay('12-07'), { mon: 'Dec', day: 7 });
  assert.equal(people.whenText(1), 'Tomorrow');
  assert.equal(people.initials('ravi kumar singh'), 'RK');
});

// ---------- shiftMonth: the calendar's month arrows ----------
const { shiftMonth } = await load('features/attendance/time');

test('shiftMonth goes back from January to December of the year before', () => {
  assert.deepEqual(shiftMonth({ year: 2027, month: 1 }, -1), { year: 2026, month: 12 });
});

test('shiftMonth goes forward from December to January of the year after', () => {
  assert.deepEqual(shiftMonth({ year: 2026, month: 12 }, 1), { year: 2027, month: 1 });
});

test('shiftMonth moves a normal month within the same year', () => {
  assert.deepEqual(shiftMonth({ year: 2026, month: 6 }, -1), { year: 2026, month: 5 });
  assert.deepEqual(shiftMonth({ year: 2026, month: 6 }, 1), { year: 2026, month: 7 });
});

test('shiftMonth handles a jump of a whole year or more', () => {
  assert.deepEqual(shiftMonth({ year: 2026, month: 3 }, 12), { year: 2027, month: 3 });
  assert.deepEqual(shiftMonth({ year: 2026, month: 3 }, -15), { year: 2024, month: 12 });
});

// ---------- passwordView: the show/hide eye on password boxes ----------
const { passwordView } = await load('password-toggle');

test('passwordView hides the password at first and offers to show it', () => {
  assert.deepEqual(passwordView(false), { type: 'password', label: 'Show password', icon: 'eye' });
});

test('passwordView shows the password as text and offers to hide it', () => {
  assert.deepEqual(passwordView(true), { type: 'text', label: 'Hide password', icon: 'eyeOff' });
});

const { words, actionWords, valueWords, detailWords } = await load('plain-words');

test('actionWords turns an audit action code into plain words', () => {
  assert.equal(actionWords('board.step_done'), 'Board: step done');
  assert.equal(actionWords('auth.login_ok'), 'Auth: login ok');
  assert.equal(actionWords('config.reloaded'), 'Config: reloaded');
  assert.equal(actionWords('reloaded'), 'Reloaded');
  assert.equal(words('stepDone'), 'step done');
});

test('valueWords shows values as short text, never raw JSON', () => {
  assert.equal(valueWords(true), 'yes');
  assert.equal(valueWords(false), 'no');
  assert.equal(valueWords(null), '—');
  assert.equal(valueWords(''), '—');
  assert.equal(valueWords([]), '—');
  assert.equal(valueWords([1, 'a']), '1, a');
  assert.equal(valueWords({ new_status: 'closed', count: 2 }), 'new status: closed, count: 2');
  assert.equal(valueWords('x'.repeat(500)).length, 200);
  assert.ok(valueWords('x'.repeat(500)).endsWith('…'));
});

test('detailWords lists each change as label and value, in order', () => {
  assert.deepEqual(detailWords({ new_status: 'closed', by_admin: true }), [
    { label: 'New status', value: 'closed' },
    { label: 'By admin', value: 'yes' },
  ]);
  assert.deepEqual(detailWords(null), []);
});

test('pageName names a portal page for the browser tab, from the menu', async () => {
  const { pageName } = await navLib();
  assert.equal(pageName('/admin/dashboard'), 'Admin overview');
  assert.equal(pageName('/admin/holidays'), 'Holidays');
  assert.equal(pageName('/admin/monitoring'), 'Employees: Monitoring'); // a tab, named with its link
  assert.equal(pageName('/admin/users/12'), 'Employees: People'); // a page under a tab (the tab wins the tie)
  assert.equal(pageName('/admin/settings/roles'), 'Roles'); // the longest match, not Manage settings
  assert.equal(pageName('/admin/approvals'), null); // no menu entry
  assert.equal(pageName('/admin/dashboardx'), null); // a different page that only starts the same
});

// ---------- Edge cases and things that must fail (portal new look) ----------

test('words copes with odd codes', () => {
  assert.equal(words('HTTPError'), 'http error');
  assert.equal(words('userIDs'), 'user ids'); // an acronym's plural stays one word
  assert.equal(words('getURLs'), 'get urls');
  assert.equal(words('step2Done'), 'step2 done');
  assert.equal(words('__double__under__'), 'double under');
  assert.equal(words('kebab-case-key'), 'kebab case key');
  assert.equal(words(''), '');
  assert.equal(words('', true), '');
  assert.equal(words('x', true), 'X');
});

test('actionWords never crashes on empty or dotted-only codes', () => {
  assert.equal(actionWords(''), '');
  assert.equal(actionWords('lead.').trim(), 'Lead:');
  assert.equal(actionWords('a.b.c'), 'A: b.c'); // only the first dot splits
});

test('valueWords: zero is a value, lists of objects keep their items apart, nested lists flatten', () => {
  assert.equal(valueWords(0), '0');
  assert.equal(valueWords(undefined), '—');
  assert.equal(valueWords({}), '—');
  assert.equal(valueWords([{ a: 1 }, { b: 2 }]), '(a: 1), (b: 2)');
  assert.equal(valueWords([[1, 2], 3]), '1, 2, 3');
  assert.equal(valueWords({ list: [true, null] }), 'list: yes, —');
});

test('valueWords never splits an emoji or a Hindi letter when it cuts', () => {
  const long = '😀'.repeat(300);
  const cut = valueWords(long);
  assert.equal(Array.from(cut).length, 200);
  assert.ok(/^(😀)+…$/u.test(cut));
  // A Hindi syllable (letter + halant + letter + vowel sign) is one letter on screen: never cut inside it
  const hindi = 'स्ते'.repeat(250);
  const hcut = valueWords(hindi);
  assert.ok(hcut.endsWith('स्ते…'), hcut.slice(-6));
  assert.equal(valueWords('a'.repeat(200)), 'a'.repeat(200)); // exactly the limit: not cut
});

test('detailWords keeps two keys that read the same', () => {
  assert.equal(detailWords({ new_status: 'a', newStatus: 'b' }).length, 2);
  assert.deepEqual(detailWords({}), []);
  assert.deepEqual(detailWords(undefined), []);
});

test('pageName: odd addresses get no wrong name', async () => {
  const { pageName } = await navLib();
  assert.equal(pageName(''), null);
  assert.equal(pageName('/'), null);
  assert.equal(pageName('/admin'), null);
  assert.equal(pageName('/admin/holidays/'), 'Holidays'); // a trailing slash
  assert.equal(pageName('/ADMIN/HOLIDAYS'), null); // addresses are exact
  assert.equal(pageName('/admin/holidays-old'), null); // only starts the same
  assert.equal(pageName('/employee/attendance'), 'Attendance: Mine');
});

// ---------- Leads list on My day: summary numbers (Phase 4b; the timer rings went with the lead timers) ----------
const { leadSummary } = await load('lead-summary');

test('leadSummary counts open, new and closed', () => {
  assert.deepEqual(leadSummary([{ status: 'new' }, { status: 'new' }, { status: 'contacted' }, { status: 'closed' }, { status: 'contacted' }]),
    { open: 4, fresh: 2, closed: 1 });
  assert.deepEqual(leadSummary([]), { open: 0, fresh: 0, closed: 0 });
});

// ---------- Admin overview: Needs you and recent activity (Phase 4c) ----------
const { needsYou, ago } = await load('needs-you');
const LINKS = { leads: '/admin/leads', approvals: '/admin/dashboard?open=approvals' };

test('needsYou lists what waits, most urgent first, in plain words', () => {
  const items = needsYou({ approvals: 1, newLeads: 5 }, LINKS);
  assert.deepEqual(items.map((i) => i.key), ['approvals', 'new']); // no "overdue leads": leads have no timers
  assert.equal(items[0].label, 'thing waits for your approval'); // one: singular
  assert.equal(items[1].label, 'new leads not contacted yet');
  assert.equal(items[1].href, '/admin/leads?status=new');
});

test('needsYou: nothing waiting is an empty list', () => {
  assert.deepEqual(needsYou({ approvals: 0, newLeads: 0 }, LINKS), []);
});

test('needsYou never lists what the person may not see (null) or nonsense counts', () => {
  assert.deepEqual(needsYou({ approvals: null, newLeads: null }, LINKS), []);
  assert.deepEqual(needsYou({ approvals: NaN, newLeads: -3 }, LINKS), []);
});

test('ago says how long ago, and copes with clocks and bad dates', () => {
  const now = Date.parse('2026-12-10T12:00:00Z');
  assert.equal(ago('2026-12-10T11:59:30Z', now), 'just now');
  assert.equal(ago('2026-12-10T12:05:00Z', now), 'just now'); // in the future: a clock that is off
  assert.equal(ago('2026-12-10T11:55:00Z', now), '5 min ago');
  assert.equal(ago('2026-12-10T09:00:00Z', now), '3 h ago');
  assert.equal(ago('2026-12-09T10:00:00Z', now), 'yesterday');
  assert.equal(ago('2026-12-01T12:00:00Z', now), '9 days ago');
  assert.equal(ago('soon', now), '');
});

// ---------- Ctrl K quick find (Phase 4d) ----------
const { placesOf, findPlaces } = await load('quick-find');
const NAVX = [
  { group: 'My work', items: [{ href: '/employee/dashboard', label: 'Today' }, { href: '/employee/chat', label: 'Chat' }] },
  { group: 'Employees', items: [
    { href: '/admin/users', label: 'Employees', tabs: [{ href: '/admin/users', label: 'People' }, { href: '/admin/people', label: 'Team' }] },
    { href: '/admin/holidays', label: 'Holidays' },
  ] },
  { group: 'Reports & settings', items: [{ href: '/admin/settings', label: 'Manage settings' }, { href: '/admin/settings/roles', label: 'Roles' }] },
];

test('placesOf lists each page once, tabs with their link name', () => {
  const p = placesOf(NAVX);
  assert.deepEqual(p.map((x) => x.label), ['Today', 'Chat', 'Employees: People', 'Employees: Team', 'Holidays', 'Manage settings', 'Roles']);
  assert.equal(new Set(p.map((x) => x.href)).size, p.length);
  // One tab only: the link itself (navFor already named it after the tab)
  assert.deepEqual(placesOf([{ group: 'G', items: [{ href: '/a', label: 'A', tabs: [{ href: '/a', label: 'A' }] }] }]).map((x) => x.label), ['A']);
  assert.deepEqual(placesOf([]), []);
});

test('findPlaces: a name that starts with the text comes first', () => {
  const p = placesOf(NAVX);
  assert.equal(findPlaces(p, 'ho')[0].label, 'Holidays');
  assert.equal(findPlaces(p, 'team')[0].label, 'Employees: Team'); // a word in the name
  assert.deepEqual(findPlaces(p, 'settings').map((x) => x.label), ['Manage settings', 'Roles']); // Roles: by its group
});

test('findPlaces: every word must match; case and spaces do not matter', () => {
  const p = placesOf(NAVX);
  assert.deepEqual(findPlaces(p, '  EMPLOYEES   team ').map((x) => x.label), ['Employees: Team']);
  assert.deepEqual(findPlaces(p, 'holidays zzz'), []);
});

test('findPlaces: nothing typed lists the first ones, and the list is capped', () => {
  const p = placesOf(NAVX);
  assert.equal(findPlaces(p, '').length, 7);
  assert.equal(findPlaces(p, '', 3).length, 3);
  assert.equal(findPlaces(p, 'e', 2).length, 2);
});

test('findPlaces never finds a page the person may not open (it only searches their own menu)', () => {
  const employeeOnly = placesOf([NAVX[0]]);
  assert.deepEqual(findPlaces(employeeOnly, 'roles'), []);
  assert.deepEqual(findPlaces(employeeOnly, 'admin'), []);
});

test('findPlaces copes with odd input', () => {
  const p = placesOf(NAVX);
  assert.deepEqual(findPlaces(p, '.*'), []); // not a regex
  assert.deepEqual(findPlaces(p, '&'), [placesOf(NAVX)[5], placesOf(NAVX)[6]]); // in "Reports & settings"
  assert.equal(findPlaces([], 'x').length, 0);
});

test('jobs: plain words for job names, setting labels, ranges and results', async () => {
  const { jobTitle, settingLabel, rangeText, resultText } = await load('jobs');
  assert.equal(jobTitle('auto_assign'), 'Auto-assign records');
  assert.equal(jobTitle('some_new_job'), 'some new job', 'an unknown job still reads');
  assert.equal(settingLabel('assign.batch_size'), 'Batch size');
  assert.equal(rangeText({ type: 'int', ge: 1, le: 30 }), '1 to 30');
  assert.equal(rangeText({ type: 'int', ge: 0 }), 'at least 0');
  assert.equal(rangeText({ type: 'int', gt: 0, lt: 10 }), '1 to 9');
  assert.equal(rangeText({ type: 'str', pattern: '^x$' }), 'HH:MM, 24-hour');
  assert.equal(rangeText({ type: 'int' }), '');
  assert.equal(resultText({ deleted: 0, taken_back: 2 }), 'deleted: 0 · taken back: 2');
  assert.equal(resultText({ given: [{ a: 1 }], skipped: 'outside assign hours' }), 'skipped: outside assign hours', 'lists and objects left out');
  for (const junk of [null, undefined, 'x']) assert.equal(resultText(junk), '');
});

// ---------- tickets: words, the list's query, sorting, SLA ----------
const tk = await load('features/tickets/tickets');

test('word: the super admin renamed it, or the word itself (blank or odd values ignored)', () => {
  assert.equal(tk.word({ terms: { 'New ticket': 'Raise request' } }, 'New ticket'), 'Raise request');
  assert.equal(tk.word({ terms: { 'New ticket': '   ' } }, 'New ticket'), 'New ticket');
  assert.equal(tk.word({ terms: { 'New ticket': 5 } }, 'New ticket'), 'New ticket');
  assert.equal(tk.word(null, 'Open'), 'Open');
  assert.equal(tk.word({ terms: {} }, 'constructor'), 'constructor'); // not the object's own property names
});

test('ticketQuery: lists repeat their key, empty values are left out, search is trimmed and encoded', () => {
  const q = new URLSearchParams(tk.ticketQuery({ ...tk.EMPTY_FILTER, q: '  a&b=c ', status: ['New', 'On hold'], assignee: [0, 7] }));
  assert.deepEqual(q.getAll('status'), ['New', 'On hold']);
  assert.deepEqual(q.getAll('assignee'), ['0', '7']);
  assert.equal(q.get('q'), 'a&b=c');
  assert.equal(q.get('severity'), null);
  assert.equal(q.get('date_from'), null);
  assert.equal(q.get('page'), '1');
});

test('nextSort: same column flips, another column sorts by it, and both go back to page 1', () => {
  const f = { ...tk.EMPTY_FILTER, page: 4 };
  assert.deepEqual([tk.nextSort(f, 'created').desc, tk.nextSort(f, 'created').page], [false, 1]);
  assert.deepEqual([tk.nextSort(f, 'title').sort, tk.nextSort(f, 'title').desc], ['title', true]);
});

test('slaState: met, breached (open or done late), due, or none', () => {
  const due = '2026-12-11T10:00:00Z', at = Date.parse(due);
  assert.equal(tk.slaState(null, null), null);
  assert.equal(tk.slaState(due, null, at - 1), 'due');
  assert.equal(tk.slaState(due, null, at + 1), 'breached');
  assert.equal(tk.slaState(due, '2026-12-11T09:59:00Z'), 'met');
  assert.equal(tk.slaState(due, '2026-12-11T10:01:00Z'), 'breached');
});

test('countWords and isDone', () => {
  assert.equal(tk.countWords('  printer   is\njammed '), 3);
  assert.equal(tk.countWords(''), 0);
  const s = { statuses: [{ key: 'New' }, { key: 'Closed', done: true }] };
  assert.equal(tk.isDone(s, 'Closed'), true);
  assert.equal(tk.isDone(s, 'Gone'), false);
});

test('eventText: each Activity line in words, renamed words used, odd details never crash', () => {
  const w = (x) => ({ Status: 'Stage', Open: 'Live' })[x] ?? x;
  assert.equal(tk.eventText({ kind: 'status', detail: { from: 'New', to: 'Open' } }, w), 'changed Stage from New to Live');
  assert.equal(tk.eventText({ kind: 'sub_project', detail: { from: null, to: 'Network' } }), 'changed Sub project from — to Network');
  assert.equal(tk.eventText({ kind: 'p1_alert', detail: { system: true } }), 'sent the P1 alert');
  assert.equal(tk.eventText({ kind: 'escalated', detail: { from: false, to: true, system: true } }), 'escalated it (past its resolution time)');
  assert.equal(tk.eventText({ kind: 'escalated', detail: { from: false, to: true } }), 'changed Escalated from no to yes');
  assert.equal(tk.eventText({ kind: 'assignees', detail: { added: [2], removed: [3] }, names: { 2: 'Asha', 3: '' } }), 'Assignees: added Asha; removed #3');
  assert.equal(tk.eventText({ kind: 'assignees', detail: {} }), 'Assignees: no change');
  assert.equal(tk.eventText({ kind: 'created', detail: null }), 'raised the ticket');
  assert.equal(tk.eventText({ kind: 'title', detail: { from: 'a', to: 'b' } }), 'changed the title');
  assert.equal(tk.eventText({ kind: 'something_new', detail: {} }), 'something_new');
});

test('mentionAt: finds the @name being typed at the cursor, not emails or finished words', () => {
  assert.deepEqual(tk.mentionAt('hi @As', 6), { start: 3, query: 'As' });
  assert.deepEqual(tk.mentionAt('@', 1), { start: 0, query: '' });
  assert.equal(tk.mentionAt('mail me at a@b.com', 18), null); // an email address
  assert.equal(tk.mentionAt('hi @Asha done', 13), null); // cursor after a space
  assert.deepEqual(tk.mentionAt('hi @Asha done', 8), { start: 3, query: 'Asha' });
});

test('keptMentions: only people whose @Name is still in the text, each once', () => {
  const p = [{ id: 1, name: 'Asha Rao' }, { id: 2, name: 'Ravi' }, { id: 1, name: 'Asha Rao' }];
  assert.deepEqual(tk.keptMentions('thanks @Asha Rao and @Ravi', p), [1, 2]);
  assert.deepEqual(tk.keptMentions('thanks @Asha', p), []);
});

test('keptMentions: a longer name never keeps a shorter one, and odd characters in names are safe', () => {
  const asha = { id: 1, name: 'Asha' }, ashaRao = { id: 2, name: 'Asha Rao' }, odd = { id: 3, name: 'R. (QA)+' };
  assert.deepEqual(tk.keptMentions('ping @Asha Rao', [asha, ashaRao]), [2]);
  assert.deepEqual(tk.keptMentions('@Asha and @Asha Rao.', [asha, ashaRao]).sort(), [1, 2]);
  assert.deepEqual(tk.keptMentions('hi @Ashalata', [asha]), []);
  assert.deepEqual(tk.keptMentions('cc @R. (QA)+, thanks', [odd]), [3]);
});

test('ringPoints: evenly round the middle, the first on top; none for no links', () => {
  assert.deepEqual(tk.ringPoints(0, 100, 100, 50), []);
  assert.deepEqual(tk.ringPoints(1, 100, 100, 50), [{ x: 100, y: 50 }]);
  assert.deepEqual(tk.ringPoints(2, 100, 100, 50), [{ x: 100, y: 50 }, { x: 100, y: 150 }]);
  assert.equal(tk.ringPoints(7, 0, 0, 10).length, 7);
});

test('eventText: links and sub-tickets, with the prefix; odd details stay readable', () => {
  assert.equal(tk.eventText({ kind: 'link', detail: { number: 12, kind: 'blocks' } }, undefined, 'KJS-'), 'linked: blocks KJS-12');
  assert.equal(tk.eventText({ kind: 'unlink', detail: { number: 3, kind: 'blocked_by' } }, undefined, 'KJS-'), 'unlinked: blocked by KJS-3');
  assert.equal(tk.eventText({ kind: 'link', detail: { kind: 'weird' } }), 'linked: relates to a ticket');
  assert.equal(tk.eventText({ kind: 'sub_ticket', detail: { number: 9 } }, undefined, 'T-'), 'added sub-ticket T-9');
});

test('ticket settings helpers: move, sub projects from text, in-use lines', () => {
  assert.deepEqual(tk.moveItem([1, 2, 3], 1, -1), [2, 1, 3]);
  assert.deepEqual(tk.moveItem([1, 2, 3], 2, 1), [1, 2, 3]);
  assert.deepEqual(tk.moveItem([1, 2, 3], 0, -1), [1, 2, 3]);
  assert.deepEqual(tk.moveItem([1], 5, 1), [1]);
  assert.deepEqual(tk.subsFromText(' Leads, Chat ,, leads,  Big   room '), ['Leads', 'Chat', 'Big room']);
  assert.deepEqual(tk.subsFromText(''), []);
  assert.deepEqual(tk.inUseLines({ severities: ['Low'], sub_projects: ['IT / Net'], odd: 'x' }), ['Severities: Low', 'Sub projects: IT / Net']);
  assert.deepEqual(tk.inUseLines(null), []);
  assert.deepEqual(tk.inUseLines('x'), []);
});

// ---------- The one Leads page: the filters live in the address (features/leadsHub/api.ts) ----------
test('Leads filters: the address round-trips, bad values fall back to "no filter", no filter = a plain address', async () => {
  const hub = await load('features/leadsHub/api');
  assert.equal(hub.filtersQuery(hub.NO_FILTERS), '');
  const f = { ...hub.NO_FILTERS, source: 'koko', state: 'unassigned', result: '', order: 'old' };
  const q = hub.filtersQuery(f);
  assert.deepEqual(hub.filtersFrom(new URLSearchParams(q.slice(1))), f); // "no result yet" ('') survives the trip
  const bad = hub.filtersFrom(new URLSearchParams('source=fax&order=sideways&date_from=13/12/2026&q=' + 'x'.repeat(300)));
  assert.equal(bad.source, '');
  assert.equal(bad.order, 'new');
  assert.equal(bad.date_from, '');
  assert.equal(bad.q.length, 100);
  assert.equal(hub.moreInUse({ ...hub.NO_FILTERS, country: 'UAE', order: 'old', q: 'abc', source: 'koko' }), 2); // search and source are on screen
});

test('tickets list: two-letter circles', () => {
  assert.equal(tk.initials('Asha Rao'), 'AR');
  assert.equal(tk.initials('  vineet   kumar  singh '), 'VS'); // first and last word, any spaces
  assert.equal(tk.initials('Nishita'), 'NI');
  assert.equal(tk.initials('X'), 'X');
  assert.equal(tk.initials(''), '?');
  assert.equal(tk.initials('   '), '?');
  assert.equal(tk.initials('ಅನಿಲ್ ಕುಮಾರ್'), 'ಅಕ'); // other scripts: whole letters, not half of one
  assert.equal(tk.initials('😀 Smile'), '😀S'); // an emoji is one letter, not two broken halves
});

test('tickets list: time in short words', () => {
  const M = 60000, H = 60 * M;
  assert.equal(tk.spanText(0), '1m'); // never "0m"
  assert.equal(tk.spanText(29 * 1000), '1m');
  assert.equal(tk.spanText(40 * M), '40m');
  assert.equal(tk.spanText(60 * M), '1h');
  assert.equal(tk.spanText(3 * H + 40 * M), '3h 40m');
  assert.equal(tk.spanText(18 * H), '18h');
  assert.equal(tk.spanText(24 * H), '1 day');
  assert.equal(tk.spanText(47 * H), '1 day');
  assert.equal(tk.spanText(4 * 24 * H), '4 days');
  assert.equal(tk.spanText(-90 * M), '1h 30m'); // a negative length reads the same
});

test('tickets list: SLA cells (Due in, Met on time, Late by)', () => {
  const now = Date.parse('2026-12-13T10:00:00Z');
  const at = (h) => new Date(now + h * 3600000).toISOString();
  assert.deepEqual(tk.slaCell(at(3 + 40 / 60), null, now), { state: 'due', text: 'Due in 3h 40m' });
  assert.deepEqual(tk.slaCell(at(-18), null, now), { state: 'breached', text: 'Late by 18h' }); // still open, late
  assert.deepEqual(tk.slaCell(at(-2), at(-1), now), { state: 'breached', text: 'Late by 1h' }); // stopped late: by how much it was late
  assert.deepEqual(tk.slaCell(at(5), at(1), now), { state: 'met', text: 'Met on time' });
  assert.deepEqual(tk.slaCell(at(0), at(0), now), { state: 'met', text: 'Met on time' }); // on the minute is on time
  assert.equal(tk.slaCell(null, null, now), null); // no SLA for this severity
  assert.equal(tk.slaCell('not a date', null, now), null); // never "Due in NaNm"
  assert.equal(tk.slaCell(at(1), 'garbage', now), null);
});

test('tickets list: breaking cases for the helpers', () => {
  const now = Date.parse('2026-12-13T10:00:00Z');
  // Far past and far future: words, not exponent numbers
  assert.equal(tk.slaCell('1970-01-01T00:00:00Z', null, now).text, 'Late by 20800 days');
  assert.match(tk.slaCell('2099-01-01T00:00:00Z', null, now).text, /^Due in \d+ days$/);
  assert.equal(tk.spanText(Number.MAX_SAFE_INTEGER).includes('e+'), false);
  // A clock stopped before the ticket was due, by milliseconds: still on time
  assert.equal(tk.slaCell('2026-12-13T10:00:00.001Z', '2026-12-13T10:00:00.000Z', now).state, 'met');
  // Time zones in the text: the same moment, the same answer
  assert.deepEqual(tk.slaCell('2026-12-13T15:29:00+05:30', null, now), { state: 'breached', text: 'Late by 1m' });
  // An empty end is "still running", not "stopped at 1970"
  assert.equal(tk.slaCell('2026-12-14T10:00:00Z', '', now).text, 'Due in 1 day');
  // Names: very long, only symbols, tabs and new lines
  assert.equal(tk.initials('a'.repeat(10000)), 'AA');
  assert.equal(tk.initials('- -'), '--');
  assert.equal(tk.initials('\tAsha\nRao\r'), 'AR');
  // An old Activity line still reads right after New was removed
  assert.equal(tk.eventText({ kind: 'status', detail: { from: 'New', to: 'Open' } }), 'changed Status from New to Open');
  // A status list with no New: the query keeps whatever is asked (old links), the server answers empty
  assert.deepEqual(new URLSearchParams(tk.ticketQuery({ ...tk.EMPTY_FILTER, status: ['New'] })).getAll('status'), ['New']);
});

test('tickets panel: widths from the config, made safe', () => {
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: 70, ticket_panel_width_min: 40, ticket_panel_width_max: 95 }), { min: 40, max: 95, start: 70 });
  assert.deepEqual(tk.panelWidths(undefined), { min: 40, max: 95, start: 70 }); // an older server: the defaults
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: 10, ticket_panel_width_min: -5, ticket_panel_width_max: 500 }), { min: 30, max: 100, start: 30 });
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: 70, ticket_panel_width_min: 90, ticket_panel_width_max: 50 }), { min: 90, max: 90, start: 90 }); // out of order: never min > max
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: NaN, ticket_panel_width_min: Infinity }), { min: 40, max: 95, start: 70 });
  const w = { min: 40, max: 95, start: 70 };
  assert.equal(tk.clampWidth(55.6, w), 56);
  assert.equal(tk.clampWidth(10, w), 40);
  assert.equal(tk.clampWidth(120, w), 95);
  assert.equal(tk.clampWidth('62', w), 62); // a width kept in the browser (text)
  for (const bad of [null, undefined, '', 'wide', NaN, {}, [], '  ']) assert.equal(tk.clampWidth(bad, w), 70);
  assert.equal(tk.widthAt(300, 1000), 70);
  assert.equal(tk.widthAt(0, 1000), 100);
  assert.equal(tk.widthAt(1200, 1000), -20); // past the right edge: clampWidth makes it the smallest
  assert.equal(tk.widthAt(10, 0), 100); // no screen width: never a division by zero
});

test('tickets: one SLA answer for the list and the panel', () => {
  const now = Date.parse('2026-12-13T10:00:00Z');
  const at = (h) => new Date(now + h * 3600000).toISOString();
  const base = { response_due: at(2), resolution_due: at(20), first_response_at: null, done_at: null };
  assert.deepEqual(tk.ticketSla(base, now).response, { state: 'due', text: 'Due in 2h', due: at(2) });
  // Closed by the raiser with no reply from anyone else: "No reply", never "Met on time"
  assert.deepEqual(tk.ticketSla({ ...base, done_at: at(-1) }, now).response, { state: 'none', text: 'No reply', due: at(2) });
  // Reopened (done_at gone) with still no reply: the clock runs again, not "Met"
  assert.equal(tk.ticketSla({ ...base, response_due: at(-5) }, now).response.text, 'Late by 5h');
  assert.equal(tk.ticketSla({ ...base, first_response_at: at(1) }, now).response.state, 'met');
  assert.equal(tk.ticketSla({ ...base, done_at: at(-1) }, now).resolution.state, 'met');
  // No SLA for this severity, or a broken date: no cell
  assert.deepEqual(tk.ticketSla({ ...base, response_due: null, resolution_due: null, done_at: at(0) }, now), { response: null, resolution: null });
  assert.equal(tk.ticketSla({ ...base, response_due: 'junk', done_at: at(0) }, now).response, null);
});
