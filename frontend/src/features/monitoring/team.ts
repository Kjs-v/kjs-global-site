// Employee Monitoring > Team today: the numbers and filters (the page draws them).
// Backend: app/services/monitoring_team_service.py (GET /monitoring/team).
import type { DayReport } from './monitoring';

export type NowState = 'WORKING' | 'BREAK' | 'MEETING' | 'LOCKED' | 'IN' | 'OUT' | 'LEAVE' | 'OFF_DUTY' | 'UNKNOWN';
export type TeamPerson = {
  user_id: number; name: string; department: string; job_title: string;
  now: NowState | null; // null = a past day
  attendance: { state: string; check_in: string | null; check_out: string | null; in_now: boolean; worked_min: number; break_min: number; on_break: boolean; meeting_min?: number; in_meeting?: boolean } | null;
  work: { calls: number; emails: number; notes: number; tasks_done: number; open_leads: number } | null;
  laptop: { status: string; online: boolean; hostname: string | null; last_seen_at: string | null; using: string | null; day: DayReport | null } | null;
};
export type TeamDay = {
  day: string; today: boolean; link: 'ok' | 'down' | 'not_set_up' | 'stale'; page_size: number;
  sees: { attendance: boolean; work: boolean }; people: TeamPerson[];
};

export const NOW_LABEL: Record<NowState, string> = {
  WORKING: 'Working', BREAK: 'On a break', MEETING: 'In a meeting', LOCKED: 'Locked', IN: 'Checked in', OUT: 'Not in', LEAVE: 'On leave', OFF_DUTY: 'Off duty', UNKNOWN: 'Unknown',
};
/** The filter buttons above the list, with who each one keeps. */
export const FILTERS: { key: string; label: string; keep: (p: TeamPerson) => boolean }[] = [
  { key: 'all', label: 'All', keep: () => true },
  { key: 'working', label: 'Working', keep: (p) => p.now === 'WORKING' || p.now === 'IN' },
  { key: 'break', label: 'On a break', keep: (p) => p.now === 'BREAK' },
  { key: 'locked', label: 'Locked', keep: (p) => p.now === 'LOCKED' },
  { key: 'out', label: 'Not in', keep: (p) => p.now === 'OUT' || p.now === 'OFF_DUTY' },
  { key: 'leave', label: 'On leave', keep: (p) => p.now === 'LEAVE' },
  { key: 'nolaptop', label: 'No laptop', keep: (p) => p.laptop === null },
  // Last: totals() reads the ones above by position
  { key: 'meeting', label: 'In a meeting', keep: (p) => p.now === 'MEETING' },
];

export function pick(people: TeamPerson[], filter: string, q: string): TeamPerson[] {
  const keep = FILTERS.find((f) => f.key === filter)?.keep ?? (() => true);
  const words = q.trim().toLowerCase();
  return people.filter((p) => keep(p) && (!words || `${p.name} ${p.department} ${p.job_title}`.toLowerCase().includes(words)));
}

/** A failed laptop part keeps the last one of the same day (`stale`), instead of emptying the columns. */
export function keepLaptops(before: TeamDay | null, next: TeamDay): TeamDay {
  if (next.link !== 'down' || !before || before.day !== next.day || (before.link !== 'ok' && before.link !== 'stale')) return next;
  const old = new Map(before.people.map((p) => [p.user_id, p.laptop]));
  return { ...next, link: 'stale', people: next.people.map((p) => ({ ...p, laptop: old.get(p.user_id) ?? null })) };
}
export const hasLaptops = (t: TeamDay) => t.link === 'ok' || t.link === 'stale';
/** The filter buttons that mean something for this day ("now" ones only today, "No laptop" only when known). */
export const filtersFor = (t: TeamDay) => FILTERS.filter((f) => f.key === 'all' || (f.key === 'nolaptop' ? hasLaptops(t) : t.today));

/** The totals on top. null = not known (no laptop data, or a part this person may not see). */
export function totals(t: TeamDay) {
  const laptops = t.link === 'ok';
  const any = laptops || t.sees.attendance;
  const pcts = t.people.map((p) => p.laptop?.day?.productive_pct).filter((x): x is number => typeof x === 'number');
  const count = (keep: (p: TeamPerson) => boolean) => (t.today ? t.people.filter(keep).length : null);
  const sum = (of: (w: NonNullable<TeamPerson['work']>) => number) => (t.sees.work ? t.people.reduce((n, p) => n + (p.work ? of(p.work) : 0), 0) : null);
  return {
    working: any ? count(FILTERS[1].keep) : null, onBreak: any ? count(FILTERS[2].keep) : null,
    locked: laptops ? count(FILTERS[3].keep) : null, onLeave: t.sees.attendance ? count(FILTERS[5].keep) : null,
    productive: pcts.length ? Math.round(pcts.reduce((a, b) => a + b, 0) / pcts.length) : null,
    calls: sum((w) => w.calls),
  };
}

/** The page (from 0) a person is on, or 0. */
export function pageOf(people: TeamPerson[], userId: number | null, size: number): number {
  const i = userId === null ? -1 : people.findIndex((p) => p.user_id === userId);
  return i < 0 ? 0 : Math.floor(i / size);
}
