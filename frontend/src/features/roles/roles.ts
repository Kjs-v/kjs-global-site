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

// What every account starts with (leads.view): not counted when comparing access (backend role_service.BASELINE)
const BASELINE = ['leads.view'];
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
