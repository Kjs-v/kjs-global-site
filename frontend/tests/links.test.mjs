// Where links lead (safe-url.ts: safeNext, ?from=, profileHref), whose day a link may open (can.ts),
// the address (address.ts), and the harness itself.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ORIGIN, compile, load } from './_load.mjs';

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

// ---------- the × back from a view or a page opened from options (view-names.ts, CloseBar, 22 Dec) ----------
const { parseView, viewHref, VIEW_TITLES } = await load('view-names');

test('parseView: each attendance view in ?view= opens that view', () => {
  for (const v of ['tabular', 'calendar', 'overtime', 'leaves', 'regularization', 'reports', 'shifts', 'list']) {
    assert.equal(parseView(v), v);
    assert.ok(VIEW_TITLES[v], `${v} has a title for its × bar`);
  }
});

test('parseView: no ?view=, an unknown or odd value opens the week list (never a crash or a blank page)', () => {
  for (const v of [null, undefined, '', 'LEAVES', 'leaves ', 'nope', 'constructor', '__proto__', 'toString', 'hasOwnProperty']) {
    assert.equal(parseView(v), 'list', String(v));
  }
});

test('viewHref: the week list is the plain page (no × there); every other view adds ?view=', () => {
  assert.equal(viewHref('/employee/attendance', 'list'), '/employee/attendance');
  assert.equal(viewHref('/employee/attendance', 'leaves'), '/employee/attendance?view=leaves');
  assert.equal(parseView(new URL(viewHref('/employee/attendance', 'shifts'), ORIGIN).searchParams.get('view')), 'shifts');
});

test('viewHref: switching views keeps the rest of the address (?from=), and the week list drops only view', () => {
  assert.equal(viewHref('/employee/attendance', 'reports', 'from=%2Fadmin%2Fapprovals'), '/employee/attendance?from=%2Fadmin%2Fapprovals&view=reports');
  assert.equal(viewHref('/employee/attendance', 'leaves', 'view=reports&from=%2Fx'), '/employee/attendance?view=leaves&from=%2Fx');
  assert.equal(viewHref('/employee/attendance', 'list', 'view=reports&from=%2Fx'), '/employee/attendance?from=%2Fx');
  assert.equal(viewHref('/employee/attendance', 'list', 'view=reports'), '/employee/attendance');
});

test('one × per page: the portal × is marked, and a page with its own × bar hides it', async () => {
  const { readFileSync } = await import('node:fs');
  const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');
  assert.match(read('shells/portal/CloseFrom.tsx'), /data-closefrom/);
  assert.match(read('shared/ui/CloseBar.tsx'), /data-closebar/);
  assert.match(read('app/globals.css'), /:has\(> \[data-closefrom\]\):has\(\[data-closebar\]\) > \[data-closefrom\] \{ display: none; \}/);
  // Its × asks "Leave anyway?" first: it moves with the guarded router, never the plain one
  assert.match(read('shared/ui/CloseBar.tsx'), /useLeaveRouter\(\)/);
  assert.doesNotMatch(read('shared/ui/CloseBar.tsx'), /\buseRouter\(\)/);
  // A view inside the page (onClose) asks too, and ?from= (the page it was opened from) wins over the fixed place
  assert.match(read('shared/ui/CloseBar.tsx'), /if \(okToLeave\(\)\) onClose\(\)/);
  assert.match(read('shared/ui/CloseBar.tsx'), /back && \(!canOpen \|\| canOpen\(back\.split\(\/\[\?#\]\/\)\[0\]\)\) \? back : /);
  // Meetings: × to Attendance only when that area is on for the person
  assert.match(read('features/meetings/MeetingsPage.tsx'), /canSee\(useMe\(\), 'attendance'\)/);
});

test('× bar on pages opened from options: each goes back to the page it was opened from', async () => {
  const { readFileSync } = await import('node:fs');
  const read = (p) => readFileSync(new URL(`../src/app/[locale]/${p}`, import.meta.url), 'utf8');
  const cases = [
    ['(admin)/admin/users/new/page.tsx', '/admin/users'],
    ['(admin)/admin/users/[id]/page.tsx', '/admin/users'],
  ];
  // Settings pages: Manage settings, or the start page for someone who may not open it (jobs.manage alone)
  for (const file of ['roles', 'jobs', 'protected']) {
    const src = read(`(admin)/admin/settings/${file}/page.tsx`);
    assert.match(src, /<CloseBar[^>]*backTo=\{backTarget\('\/admin\/settings', me\.permissions\)\}/, file);
    assert.doesNotMatch(src, />Config files<|>Roles<\/Link>/, file);
    assert.match(src, /canOpen=\{\(p\) => mayOpen\(p, me\.permissions\)\}/, file);
  }
  for (const [file, back] of cases) {
    const src = read(file);
    assert.match(src, new RegExp(`<CloseBar[^>]*backTo="${back.replace(/\//g, '\\/')}"`), file);
    // Forbidden: the old ways back stay gone, so a page never has two (a breadcrumb or a "Config files" button)
    assert.doesNotMatch(src, /aria-label="Breadcrumb"|>Config files</, file);
    assert.match(src, /canOpen=\{\(p\) => mayOpen\(p, me\.permissions\)\}/, `${file}: a ?from= page they may not open is skipped`);
  }
});

test('the portal × shows on every screen size now (no computer-only class), with a 44px target', async () => {
  const { readFileSync } = await import('node:fs');
  const src = readFileSync(new URL('../src/shells/portal/CloseFrom.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(src, /hidden justify-end lg:flex/);
  assert.match(src, /h-11 w-11/);
});

test('Edit user links carry ?from=, so its × comes back to All approvals or the dashboard, not the Users list', async () => {
  const { readFileSync } = await import('node:fs');
  const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');
  assert.match(read('features/dashboard/StaffTable.tsx'), /withFrom\(`\/admin\/users\/\$\{u\.id\}`, from\)/);
  assert.match(read('features/approvals/ApprovalsInbox.tsx'), /withFrom\(`\/admin\/users\/\$\{u\.id\}`, from\)/);
  assert.match(read('app/[locale]/(admin)/admin/approvals/page.tsx'), /<ApprovalsInbox from="\/admin\/approvals" \/>/);
});
