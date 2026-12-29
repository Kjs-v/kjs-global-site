// Who may open which page and see which link (shells/portal/nav.ts, nav-order.ts), who may do what
// (can.ts, roles.ts), and the browser tab's page name.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { pathToFileURL } from 'node:url';
import ts from 'typescript';
import { OUT, SRC, load } from './_load.mjs';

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
  '/admin/dashboard': ['staff.approve'], '/admin/approvals': ['staff.approve', 'attendance.manage', 'files.approve', 'leave.approve_hr'], // HR's leave step: 22 Dec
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
  '/admin/leave': ['leave.approve_hr', 'leave.manage', 'leave.adjust'], // new 22 Dec: balances, types, policies, runs
  '/admin/lead-harvest': ['harvest.view'], // new 23 Dec: the lead platform inside the portal
  // 23 Dec: its pages, one each (Lead finder menu group); later the same day: four, the other screens are tabs inside them
  ...Object.fromEntries(['prospects', 'tasks', 'reports', 'agent'].map((v) => [`/admin/lead-harvest/${v}`, ['harvest.view']])),
  '/admin/bot': ['bot.manage'], // new 23 Dec: Manage KJS Bot (super admin)
  '/admin/announcements': ['announcements.send'], // new 29 Dec: one message to all staff
  '/admin/screen': ['screen.manage'], // new 15 Dec: Manage dashboard, the office TV (super admin)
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
  for (const p of ['/employee/monitoring', '/employee/me', '/employee/leave-approvals']) assert.equal(nav.mayOpen(p, []), true, p); // everyone's own
  // Chat and Today stay (Vineet, 7 Dec: chat as it is)
  for (const p of ['/employee/dashboard', '/employee/chat']) assert.ok(links.includes(p), p);
  const staff = nav.navFor({ permissions: [], modules: {} }).flatMap((g) => g.items).map((i) => i.label);
  assert.deepEqual(staff, ['Today', 'Chat', 'Attendance', 'My order boards', 'Tasks & Track']);
  // No order board: the link goes, nothing else does; the page still opens (a bell's link)
  const without = nav.navFor({ permissions: [], modules: {} }, true).flatMap((g) => g.items).map((i) => i.label);
  assert.deepEqual(without, ['Today', 'Chat', 'Attendance', 'Tasks & Track']);
  assert.equal(nav.mayOpen('/employee/order-boards', []), true);
  // My batches is for people who work on leads (HR doesn't; the leads.view tick brings it back)
  const batches = (permissions, modules = {}) => nav.navFor({ permissions, modules }).flatMap((g) => g.items).some((i) => i.label === 'My batches');
  assert.equal(batches(['staff.approve', 'attendance.manage', 'calendar.edit', 'tasks.assign', 'audit.view']), false);
  assert.equal(batches(['leads.assign']), false); // only gives leads out
  assert.equal(batches(['leads.view']), true);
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
  assert.deepEqual(group.items.map((i) => i.label), ['Employees', 'Leave', 'Holidays']);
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
  assert.deepEqual([att([]).label, att([]).href], ['Attendance', '/employee/attendance']); // staff: Mine and Meetings
  assert.deepEqual(nav.tabsFor(nav.ATTENDANCE_TABS, me([])).map((t) => t.label), ['Mine', 'Meetings']);
  assert.deepEqual(nav.tabsFor(nav.ATTENDANCE_TABS, me(['attendance.manage'])).map((t) => t.label), ['Mine', 'Team', 'Meetings']);
  assert.deepEqual([att(['attendance.manage']).label, att(['attendance.manage']).href], ['Attendance', '/employee/attendance']);
  assert.equal(nav.mayOpen('/admin/team-attendance', []), false);
  // No more "My attendance"
  assert.ok(!nav.NAV.flatMap((g) => g.items).some((i) => i.label === 'My attendance'));
});

test('sidebar heading: goes to the first page of its group that this person may open', async () => {
  const nav = await navLib();
  const first = (perms) => Object.fromEntries(nav.navFor({ permissions: perms, modules: {} }).map((g) => [g.group, nav.firstPage(g)]));
  // Staff: My work opens Today, Lead & Task opens Leads
  assert.deepEqual(first(['leads.view']), { 'My work': '/employee/dashboard', 'Lead & Task': '/employee/leads' });
  // Only monitoring: Employees opens Employee Monitoring (its only tab), not People
  assert.equal(first(['monitoring.view'])['Employees'], '/admin/monitoring');
  // Not allowed the first link of a group: the next one it can open
  assert.equal(first(['catalog.edit', 'content.edit'])['Global Site'], '/admin/products');
  assert.equal(first(['content.edit'])['Global Site'], '/admin/website');
  // Every heading leads to a page this person may open
  for (const perms of [[], ['leads.view'], ['monitoring.view'], ['calendar.edit'], EVERY_PERM])
    for (const g of nav.navFor({ permissions: perms, modules: {} }))
      assert.ok(nav.mayOpen(nav.firstPage(g), perms), `${g.group} heading goes to ${nav.firstPage(g)}, refused for ${perms}`);
  // A group with no links (never from navFor, but just in case) gives null, not a crash
  assert.equal(nav.firstPage({ group: 'Empty', items: [] }), null);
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

test('permissionAreas: every permission the backend has shows once, with a short name; an unknown one goes to Other', async () => {
  const { permissionAreas } = await load('roles');
  // The real list, read from the backend's code: a permission added there without a short name fails here
  const py = readFileSync(join(SRC, '../../backend/app/core/permissions.py'), 'utf8');
  const keys = [...py.split('PERMISSIONS: dict[str, str] = {')[1].split('\n}')[0].matchAll(/^    "([a-z_.]+)":/gm)].map((m) => m[1]);
  assert.ok(keys.length >= 34, `read ${keys.length} permissions`);
  const rows = keys.map((key) => ({ key, label: `L ${key}`, can_give: true }));
  const areas = permissionAreas(rows);
  const shown = areas.flatMap((a) => a.rows);
  assert.deepEqual(shown.map((r) => r.key).sort(), [...keys].sort(), 'each exactly once');
  assert.equal(areas.length, 8);
  assert.equal(areas.some((a) => a.area === 'Other'), false, 'give the new permission a short name in roles.ts (PERMISSION_AREAS)');
  assert.ok(shown.every((r) => r.name && r.detail && r.can_give === true), 'the server fields are kept');
  const extra = permissionAreas([{ key: 'shipping.new', label: 'New thing' }, { key: 'leads.view', label: 'x' }, null, { key: '' }]);
  assert.deepEqual(extra.map((a) => [a.area, a.rows.map((r) => r.name)]), [['Leads', ['Own leads']], ['Other', ['New thing']]]);
  for (const junk of [null, undefined, 'x']) assert.deepEqual(permissionAreas(junk), []);
});

test('heldAreas (staff table): role + extras counted once, what is missing is said, nothing they have is lost', async () => {
  const { heldAreas } = await load('roles');
  const perms = ['leads.view', 'leads.view_all', 'catalog.edit', 'audit.view'].map((key) => ({ key, label: key }));
  const see = (u, list = perms) => heldAreas(list, u).map((a) => [a.area, `${a.on}/${a.rows.length}`]);
  const u = { role_id: 2, role_permissions: ['leads.view', 'audit.view'], permissions: ['leads.view'] };
  assert.deepEqual(see(u), [['Leads', '1/2'], ['Files and activity log', '1/1']], 'in both: once; an area with nothing is left out');
  assert.deepEqual(heldAreas(perms, u)[0].rows.map((p) => [p.name, p.has]), [['Own leads', true], ["Everyone's leads", false]]);
  // No role: the server gives leads.view (a left-over copy of a role's permissions doesn't count)
  assert.deepEqual(see({ role_id: null, role_permissions: ['audit.view'], permissions: [] }), [['Leads', '1/2']]);
  assert.deepEqual(see({ role_id: 2, role_permissions: [], permissions: [] }), []);
  // One the server's list doesn't know: still shown, by its code
  assert.deepEqual(see({ role_id: 2, role_permissions: [], permissions: ['new.thing'] }), [['Other', '1/1']]);
  assert.deepEqual(see(u, null), [['Leads', '1/1'], ['Files and activity log', '1/1']], 'no list from the server: what they have still shows');
});

test('personTick: greyed from the role, by the server, or role-only; an extra stays removable', async () => {
  const { personTick } = await load('roles');
  const t = (key, chosen = [], role = [], can_give = true) => { const { on, locked } = personTick({ key, can_give }, chosen, role); return [on, locked]; };
  assert.deepEqual(t('catalog.edit'), [false, false]);
  assert.deepEqual(t('catalog.edit', ['catalog.edit']), [true, false]);
  assert.deepEqual(t('catalog.edit', [], ['catalog.edit']), [true, true], 'the role gives it');
  assert.deepEqual(t('catalog.edit', ['catalog.edit'], ['catalog.edit']), [true, false], 'both: the extra can go');
  assert.deepEqual(t('jobs.manage', ['jobs.manage'], [], false), [true, true], 'the server says no');
  assert.deepEqual(t('leads.view', ['leads.view']), [true, true]);
  assert.deepEqual(t('leads.view'), [false, true]);
  for (const key of ['roles.manage', 'tickets.manage', 'screen.manage']) {
    assert.deepEqual(t(key), [false, true], `${key}: only through a role`);
    assert.deepEqual(t(key, [key]), [true, false], `${key} held from before: removable`);
  }
});

// The card as drawn (server render): roles.ts, PermissionList and ApproveCard in one file, what they import stubbed
async function drawApproveCard(user, perms) {
  const code = ['features/roles/roles.ts', 'features/roles/PermissionList.tsx', 'features/approvals/ApproveCard.tsx']
    .map((f) => readFileSync(join(SRC, f), 'utf8').replace(/^import\b[\s\S]*?from\s*['"][^'"]+['"];?/gm, '').replace(/^export default /gm, '')).join('\n');
  const stubs = `import React, { useId, useState } from '${import.meta.resolve('react')}';
    const Icon = () => null, useToast = () => () => {}, buttonClass = () => '', fmtIST = String;`;
  const js = ts.transpileModule(`${stubs}\n${code}\nexport { ApproveCard };`, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.React }, fileName: 'card.tsx',
  }).outputText;
  const file = join(OUT, 'approve-card.mjs');
  writeFileSync(file, js);
  const { ApproveCard } = await import(pathToFileURL(file).href);
  const { createElement } = (await import('react')).default;
  const { renderToStaticMarkup } = (await import('react-dom/server')).default;
  return renderToStaticMarkup(createElement(ApproveCard, { user, perms, onDone() {} }));
}

test('approving a sign-up: an area their role opens never says "No access"', async () => {
  const user = { id: 1, name: 'Asha Rao', email: 'a@example.com', phone: null, role: 'employee', status: 'pending', permissions: [], created_at: '2026-12-01T00:00:00Z' };
  const perms = [{ key: 'attendance.manage', label: 'x' }, { key: 'leave.approve_hr', label: 'x' }, { key: 'leave.manage', label: 'x' }];
  const role_permissions = ['attendance.manage', 'leave.approve_hr'];
  const withRole = await drawApproveCard({ ...user, role_id: 2, role_permissions }, perms);
  assert.match(withRole, /Team attendance, HR leave approval/);
  assert.match(withRole, />2 of 3</);
  assert.doesNotMatch(withRole, /No access/);
  assert.equal(withRole.split('(from their role)').length - 1, 2, 'both greyed, so not ticked again as extras');
  // No role: nothing comes from one
  const noRole = await drawApproveCard({ ...user, role_id: null, role_permissions: [] }, perms);
  assert.match(noRole, /No access/);
  assert.match(noRole, />0 of 3</);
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

// ---------- pageName: the browser tab's name, from the menu (shells/portal/nav.ts) ----------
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

test('Leave: in the menu for HR as soon as the switch is not off, never by permission alone', async () => {
  const nav = await navLib();
  const has = (me) => nav.navFor(me).some((g) => g.items.some((n) => n.href === '/admin/leave'));
  for (const p of ['leave.approve_hr', 'leave.manage', 'leave.adjust']) {
    assert.equal(has({ permissions: [p], limits: { leave_setup: 1 } }), true, p);
    assert.equal(has({ permissions: [p], limits: { leave_setup: 0 } }), false, `${p}, switched off`);
    assert.equal(has({ permissions: [p] }), false, `${p}, an older server`);
  }
  assert.equal(has({ permissions: ['attendance.manage'], limits: { leave_setup: 1 } }), false);
});
