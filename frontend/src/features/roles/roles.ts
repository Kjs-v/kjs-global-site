// Roles: the pure rules of Settings > Roles (tests/lib.test.mjs checks them).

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

/** Same ticks, whatever the order (an unchanged role isn't saved). */
export function samePermissions(a: string[] | null | undefined, b: string[] | null | undefined): boolean {
  const x = new Set(a ?? []), y = new Set(b ?? []);
  return x.size === y.size && [...x].every((p) => y.has(p));
}

/** Tick or untick one permission (a new list each time). */
export function toggle(list: string[], key: string): string[] {
  return list.includes(key) ? list.filter((p) => p !== key) : [...list, key];
}
