// Roles: the pure rules of Settings > Roles (tests/permissions.test.mjs checks them).

export type PermissionRow = { key: string; label: string };

// The area a permission belongs to, by the word before its dot ("leads.view" -> Leads). An unknown area keeps its word.
const AREAS: Record<string, string> = {
  leads: 'Leads', catalog: 'Products', staff: 'Staff', audit: 'Activity log', calendar: 'Holidays',
  attendance: 'Attendance', boards: 'Order boards', assign: 'Auto-assign', content: 'Website', website: 'Website',
  tasks: 'Tasks', files: 'Files', insights: 'Reports', monitoring: 'Monitoring', roles: 'Roles',
};

/** The permissions grouped by area, areas in a fixed order (then any new one), each in the API's order. */
export function groupPermissions(rows: PermissionRow[] | null | undefined): { area: string; rows: PermissionRow[] }[] {
  const out = new Map<string, PermissionRow[]>();
  for (const r of Array.isArray(rows) ? rows : []) {
    if (typeof r?.key !== 'string' || !r.key) continue;
    const word = r.key.split('.')[0];
    const area = AREAS[word] ?? word.charAt(0).toUpperCase() + word.slice(1);
    out.set(area, [...(out.get(area) ?? []), r]);
  }
  const order = [...new Set(Object.values(AREAS))];
  return [...out].sort(([a], [b]) => {
    const ia = order.indexOf(a), ib = order.indexOf(b);
    return (ia < 0 ? 999 : ia) - (ib < 0 ? 999 : ib) || a.localeCompare(b);
  }).map(([area, list]) => ({ area, rows: list }));
}

// The 8 areas a person's permissions are shown in (PermissionList), each permission with a short name and one line of
// detail. Names only: what a permission does is decided by the server (backend permissions.py). A key missing here
// still shows, under "Other", with the server's own words.
const PERMISSION_AREAS: [area: string, items: Record<string, [name: string, detail: string]>][] = [
  ['Leads', {
    'leads.view': ['Own leads', 'See and work on website and Koko leads'],
    'leads.view_all': ["Everyone's leads", 'See leads assigned to anyone, not only their own'],
    'leads.assign': ['Assign leads', 'Give leads and records to people; raises a ticket for each'],
    'leads.download': ['Download leads', 'Lead data as Excel'],
  }],
  ['Lead harvesting', {
    'harvest.view': ['See harvested leads', "Also search tasks, block list, reports and the agent's status"],
    'harvest.work': ['Work harvested leads', 'Notes, calls, status, follow-ups, send to the portal'],
    'harvest.manage': ['Manage the agent', 'Search tasks, block list, review queue, fair contacts, all leads'],
    'records.lead_agent': ['Lead agent records', "Which buyer records came from the lead agent, and the agent's status"],
  }],
  ['Products and website', {
    'catalog.edit': ['Products', 'Add and edit products'],
    'content.edit': ['Website text', 'Edit website text, offers and Koko knowledge'],
    'website.layout': ['Website builder', 'The sections of each page and the client packs shown'],
    'insights.view': ['Website insights', 'What visitors view, search and click'],
  }],
  ['Tasks and orders', {
    'tasks.assign': ['Give tasks', "Give tasks to other staff and see everyone's tasks"],
    'boards.manage': ['Order boards', 'Create and run order boards'],
    'assign.manage': ['Auto-assign', 'Set up and run auto-assign'],
  }],
  ['Attendance and leave', {
    'attendance.manage': ['Team attendance', 'See it and approve regularizations'],
    'attendance.download': ['Download attendance', 'Team attendance and leave as Excel, only what they may see on screen'],
    'calendar.edit': ['Holiday calendar', 'Manage the holiday calendar'],
    'leave.approve_hr': ['HR leave approval', 'The second approval, after the manager'],
    'leave.adjust': ['Adjust leave balance', "Add or take days by hand on someone's balance"],
    'leave.manage': ['Leave rules', 'Types, policies and the go-live date'],
  }],
  ['People and monitoring', {
    'staff.approve': ['Approve new staff', 'Also set their permissions'],
    'people.view': ['Employees window', 'On the attendance page: lists, trees, absent today, birthdays'],
    'people.manage': ['Build the hierarchy', 'Place people, set department and manager, remove'],
    'monitoring.view': ['Employee Monitoring', 'Live status, alerts and reports of the people who report to them'],
    'monitoring.approve': ['Laptop unlock requests', 'Approve or reject those of the people who report to them'],
  }],
  ['Files and activity log', {
    'files.approve': ['File deletion', 'Approve requests to delete files'],
    'audit.view': ['Activity log', 'See the audit log'],
  }],
  ['Admin controls', {
    'roles.give_equal': ['Give an equal role', 'May give a role equal to their own, not only roles below it'],
    'jobs.manage': ['Background jobs', 'Switch each one on or off, run it now, see how it last ran'],
    'permissions.give_protected': ['Give protected permissions', 'Give and remove them (a trusted admin; the super admin gives it)'],
    'announcements.send': ['Announcements', 'Send one to all staff and see who has read it'],
    'tickets.manage': ['Ticket settings', 'Words, lists, SLA, auto-assign, P1, and deleting tickets'],
    'screen.manage': ['Office TV screen', 'Its pages, pop-ups, sales targets, people shown and connected TVs'],
    'bot.manage': ['KJS Bot', 'Its instructions, limits, pausing its AI, and its usage'],
    'roles.manage': ['Manage roles', 'Add, edit and delete roles'],
  }],
];

export type NamedPermission<P extends PermissionRow = PermissionRow> = P & { name: string; detail: string };

/** The permissions the server sent, in the 8 areas with their short names; unknown ones last, under "Other". Every row
 *  comes out exactly once; an area with none is left out. */
export function permissionAreas<P extends PermissionRow>(rows: P[] | null | undefined): { area: string; rows: NamedPermission<P>[] }[] {
  const left = new Map((Array.isArray(rows) ? rows : []).filter((r) => typeof r?.key === 'string' && r.key).map((r) => [r.key, r]));
  const out = PERMISSION_AREAS.map(([area, items]) => ({
    area,
    rows: Object.entries(items).flatMap(([key, [name, detail]]) => {
      const r = left.get(key);
      left.delete(key);
      return r ? [{ ...r, name, detail }] : [];
    }),
  }));
  out.push({ area: 'Other', rows: [...left.values()].map((r) => ({ ...r, name: r.label, detail: '' })) });
  return out.filter((a) => a.rows.length > 0);
}

// Only a role gives these: the server refuses them as one person's extra tick (role_service.check_can_give)
const ROLE_ONLY = ['roles.manage', 'tickets.manage', 'screen.manage', 'bot.manage'];

/** One permission's tick for a person: `chosen` = their own extras, `fromRole` = what their role gives. `note` says why
 *  it is greyed (or that the role gives it too). */
export function personTick(p: { key: string; can_give?: boolean }, chosen: string[], fromRole: string[] = []): { on: boolean; locked: boolean; note?: string } {
  const extra = chosen.includes(p.key), role = fromRole.includes(p.key);
  // Greyed only when the role alone gives it: an extra the role also gives stays removable (else it would sit hidden
  // and outlive the role dropping it)
  if (role && !extra) return { on: true, locked: true, note: 'from their role' };
  if (p.key === 'leads.view') return { on: extra, locked: true, note: extra ? undefined : 'only through a role' };
  if (p.can_give === false) return { on: extra, locked: true, note: ROLE_ONLY.includes(p.key) ? 'only through a role' : 'you may not change this one' };
  // Held as an extra from before: still removable, or nothing else could be saved for this person
  if (ROLE_ONLY.includes(p.key) && !extra) return { on: false, locked: true, note: 'only through a role' };
  return { on: extra, locked: false, note: role ? 'also from their role' : undefined };
}

// What every account starts with (leads.view): not counted when comparing access (backend role_service.BASELINE)
const BASELINE = ['leads.view'];

export type HeldArea = { area: string; on: number; rows: (NamedPermission & { has: boolean })[] };

/** What one person has, for the staff table: only the areas they have something in, each with every permission of the
 *  area and whether they have it. Same rule as the server (permissions.effective_permissions): the role's permissions
 *  plus their own extras; with no role, everyone starts with leads.view. One the server's list doesn't know still
 *  shows, under "Other", by its code. */
export function heldAreas(perms: PermissionRow[] | null | undefined, u: { role_id?: number | null; role_permissions?: string[]; permissions: string[] }): HeldArea[] {
  const held = new Set([...(u.role_id != null ? u.role_permissions ?? [] : BASELINE), ...u.permissions]);
  const list = Array.isArray(perms) ? perms : [];
  const known = new Set(list.map((p) => p?.key));
  const unknown = [...held].filter((key) => !known.has(key)).map((key) => ({ key, label: key }));
  return permissionAreas([...list, ...unknown])
    .map(({ area, rows }) => {
      const all = rows.map((p) => ({ ...p, has: held.has(p.key) }));
      return { area, on: all.filter((p) => p.has).length, rows: all };
    })
    .filter((a) => a.on > 0);
}

// Given person by person: never makes you "senior" (backend permissions.UNRANKED)
const UNRANKED = ['jobs.manage'];

/** The roles this person may give, by the server's own rules (role_service.check_can_give), so the picker never offers
 *  one the server would refuse: the super admin (roles.manage) gives any; anyone else only roles within their own
 *  access, never the Super admin role, and their own level only with "May give a role equal to their own". */
export function givableRoles<R extends { permissions: string[]; is_locked: boolean; can_give?: boolean }>(
  roles: R[] | null | undefined, me: { permissions?: string[] } | null | undefined,
): R[] {
  const mine = new Set(Array.isArray(me?.permissions) ? me.permissions : []);
  if (!Array.isArray(roles) || mine.size === 0) return [];
  // The server says per role (it knows the protected list, which the browser is never sent): use its answer
  if (roles.length > 0 && roles.every((r) => typeof r.can_give === 'boolean')) return roles.filter((r) => r.can_give);
  if (mine.has('roles.manage')) return roles;
  const myLevel = [...mine].filter((p) => !BASELINE.includes(p) && !UNRANKED.includes(p));
  return roles.filter((r) => {
    if (r.is_locked) return false;
    const asked = (r.permissions ?? []).filter((p) => !BASELINE.includes(p));
    if (asked.includes('roles.manage') || !asked.every((p) => mine.has(p))) return false;
    if (asked.some((p) => UNRANKED.includes(p))) return false; // until plan F: the super admin only gives these
    const askedLevel = asked.filter((p) => !UNRANKED.includes(p));
    const equal = askedLevel.length === myLevel.length; // all of theirs within mine, and as many: the same level
    return !equal || mine.has('roles.give_equal');
  });
}

/** Same ticks, whatever the order (an unchanged role isn't saved). */
export function samePermissions(a: string[] | null | undefined, b: string[] | null | undefined): boolean {
  const x = new Set(a ?? []), y = new Set(b ?? []);
  return x.size === y.size && [...x].every((p) => y.has(p));
}

/** Tick or untick one permission (a new list each time). */
export function toggle(list: string[], key: string): string[] {
  return list.includes(key) ? list.filter((p) => p !== key) : [...list, key];
}
