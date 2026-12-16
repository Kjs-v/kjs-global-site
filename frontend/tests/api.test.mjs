// api() and upload() (shared/lib/api.ts), portal areas on / off (modules.ts), the one "anything new?" check
// (updates.ts) and waiting for a sleeping server (server-wake.ts).
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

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
  assert.equal(areaOfPath('/en/employee/meetings'), 'meetings'); // the Meetings tab goes when meetings is off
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

test('updates: a hidden tab checks every hidden_check_seconds (60 s = every second tick), never when 0', async () => {
  let clock = 0;
  const env = fakeEnv(Array(10).fill(counters(0)));
  env.now = () => clock;
  const s = createUpdatesStore(env);
  s.subscribe(() => {});
  assert.equal(env.calls, 1);
  env.visible = false;
  const tick = (ms) => { clock += ms; env.timers[0].fn(); };
  tick(30_000);
  assert.equal(env.calls, 1); // off by default
  s.setHiddenEvery(60_000);
  tick(30_000);
  assert.equal(env.calls, 2); // 60 s since the last check
  tick(30_000);
  assert.equal(env.calls, 2);
  tick(30_000);
  assert.equal(env.calls, 3);
});

test('updates: after "not logged in" (401) a hidden tab stops asking; looking at it again starts over', async () => {
  let clock = 0;
  const env = fakeEnv([counters(0), Promise.reject(Object.assign(new Error('401'), { status: 401 })), counters(1)]);
  env.now = () => clock;
  const s = createUpdatesStore(env);
  s.setHiddenEvery(60_000);
  s.subscribe(() => {});
  env.visible = false;
  const tick = (ms) => { clock += ms; env.timers[0].fn(); };
  tick(60_000);
  await settle();
  assert.equal(env.calls, 2); // this one said 401
  tick(60_000); tick(60_000);
  assert.equal(env.calls, 2); // hidden: no more asking
  env.visible = true;
  s.onVisible();
  assert.equal(env.calls, 3);
});

test('updates: the answers of a hidden tab reach only the mention watcher, never the page lists', async () => {
  let clock = 0;
  const env = fakeEnv([counters(0), counters(5), counters(5)]);
  env.now = () => clock;
  const s = createUpdatesStore(env);
  s.setHiddenEvery(60_000);
  let page = 0, watcher = 0;
  s.subscribe(() => page++);
  s.subscribeAny(() => watcher++);
  await settle();
  assert.deepEqual([page, watcher], [1, 1]); // first answer: both
  env.visible = false;
  clock += 60_000; env.timers[0].fn();
  await settle();
  assert.equal(s.getAny().notifications, 5);
  assert.deepEqual([page, watcher], [1, 2]); // hidden: the page didn't reload
  assert.equal(s.get().notifications, 0);
  env.visible = true;
  s.onVisible();
  await settle();
  assert.deepEqual([page, s.get().notifications], [2, 5]); // back on the tab: the page catches up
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
