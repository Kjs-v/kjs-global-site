// The Employees window's helpers (no React): trees, counts, search, birthdays. Tested in tests/admin.test.mjs.
import type { DayState, PersonRow } from './api';

export const AWAY: DayState[] = ['leave', 'half_day', 'absent'];

export const STATE_LABEL: Record<DayState, string> = {
  present: 'Present', leave: 'On leave', half_day: 'Half day', not_joined: 'Not joined yet', holiday: 'Holiday',
  off: 'Day off', not_in_yet: 'Not in yet', absent: 'Absent',
};

export function counts(people: PersonRow[]) {
  return {
    total: people.length,
    present: people.filter((p) => p.state === 'present').length,
    leave: people.filter((p) => p.state === 'leave' || p.state === 'half_day').length,
    absent: people.filter((p) => p.state === 'absent').length,
    away: people.filter((p) => AWAY.includes(p.state)).length,
    birthdaysToday: people.filter((p) => p.birthday_in_days === 0).length,
  };
}

/** Every word of the search must be in the name, job title or department (any letter case). */
export function matches(p: { name: string; job_title: string; department: string | null }, q: string): boolean {
  const text = `${p.name} ${p.job_title} ${p.department ?? ''}`.toLowerCase();
  return q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => text.includes(w));
}

/** The people under each manager (by id), each list in name order. */
export function childrenOf(people: PersonRow[]): Map<number | null, PersonRow[]> {
  const ids = new Set(people.map((p) => p.id));
  const out = new Map<number | null, PersonRow[]>();
  for (const p of people) {
    const key = p.manager_id !== null && ids.has(p.manager_id) ? p.manager_id : null; // the tops (no manager here)
    out.set(key, [...(out.get(key) ?? []), p]);
  }
  for (const list of out.values()) list.sort((a, b) => a.name.localeCompare(b.name));
  return out;
}

/** Everyone under `id`, all levels down (a manager can't be moved under one of them: a loop). Stops on a loop. */
export function below(people: PersonRow[], id: number): Set<number> {
  const kids = childrenOf(people);
  const seen = new Set<number>();
  const todo = [id];
  while (todo.length) {
    for (const k of kids.get(todo.pop()!) ?? []) {
      if (!seen.has(k.id) && k.id !== id) {
        seen.add(k.id);
        todo.push(k.id);
      }
    }
  }
  return seen;
}

/** The columns of a clickable tree: column 0 = the tops; each picked box opens its people in the next column.
 *  `path` = the ids picked so far (one per column). A picked id no longer in that column ends the path there. */
export function columns<T extends { id: number }>(roots: T[], kidsOf: (n: T) => T[], path: number[]): T[][] {
  const cols: T[][] = [];
  let nodes = roots;
  for (let depth = 0; nodes.length && depth < 50; depth++) { // 50: a safety stop, far deeper than any company
    cols.push(nodes);
    const picked = nodes.find((n) => n.id === path[depth]);
    nodes = picked ? kidsOf(picked) : [];
  }
  return cols;
}

/** Upcoming birthdays (today first), within the window the server worked out. */
export function upcoming(people: PersonRow[]): PersonRow[] {
  return people.filter((p) => p.birthday_in_days !== null)
    .sort((a, b) => a.birthday_in_days! - b.birthday_in_days! || a.name.localeCompare(b.name));
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "12-07" -> { mon: "Dec", day: 7 } (the server sends month-day only). */
export function monthDay(mmdd: string): { mon: string; day: number } {
  const [m, d] = mmdd.split('-').map(Number);
  return { mon: MONTHS[m - 1] ?? '', day: d };
}

export function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).map((w) => w[0]).join('').slice(0, 2).toUpperCase();
}

export function whenText(days: number): string {
  return days === 0 ? 'Today' : days === 1 ? 'Tomorrow' : `In ${days} days`;
}
