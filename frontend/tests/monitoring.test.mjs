// Employee monitoring: breaks, one employee's day, reports, the live connection, Team today, open apps and tabs.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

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
const { createMonitorStream, createMonitorCount, lockCause, openedByAdmin, stateLabel, minutes, FALLBACK_REFRESH_SECONDS } = await load('monitoring', '',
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
test('unlocked by an admin shows also after a rejected request', () => {
  assert.equal(openedByAdmin({ status: 'approved', decision: 'rejected' }), true);
  assert.equal(openedByAdmin({ status: 'approved', decision: null }), true);
  assert.equal(openedByAdmin({ status: 'approved', decision: 'approved' }), false); // the request itself was approved
  assert.equal(openedByAdmin({ status: 'rejected', decision: 'rejected' }), false); // still locked
});
test('why a laptop was locked: by an admin, or the working time it was closed', () => {
  assert.equal(lockCause({ kind: 'admin', message: 'Call IT', working_gap_min: 0 }), 'locked by an admin ("Call IT")');
  assert.equal(lockCause({ kind: 'admin', message: null, working_gap_min: 0 }), 'locked by an admin');
  assert.equal(lockCause({ kind: 'idle', message: null, working_gap_min: 16 }), '16 min of working time');
  assert.equal(lockCause({ working_gap_min: 25 }), '25 min of working time'); // an older monitoring server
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
