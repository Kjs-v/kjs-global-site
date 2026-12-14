// Admin pages: the Employees window, audit plain words, Needs you, Ctrl K quick find and background jobs.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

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

// ---------- Activity log page numbers (features/audit/pages.ts) ----------
const auditPages = await load('features/audit/pages');

test('audit pages: 7 pages or fewer shows every number', () => {
  assert.deepEqual(auditPages.pageNumbers(1, 1), [1]);
  assert.deepEqual(auditPages.pageNumbers(3, 7), [1, 2, 3, 4, 5, 6, 7]);
});

test('audit pages: many pages keep first, last and the neighbours, with gaps', () => {
  assert.deepEqual(auditPages.pageNumbers(1, 20), [1, 2, '…', 20]);
  assert.deepEqual(auditPages.pageNumbers(10, 20), [1, '…', 9, 10, 11, '…', 20]);
  assert.deepEqual(auditPages.pageNumbers(20, 20), [1, '…', 19, 20]);
  assert.deepEqual(auditPages.pageNumbers(3, 20), [1, 2, 3, 4, '…', 20]); // a gap of one page shows the number, not '…'
});
