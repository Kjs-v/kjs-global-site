// Employee Monitoring > One employee: the answer's shape and the day bar's numbers (the page draws them).
// Backend: app/services/monitoring_person_service.py (GET /monitoring/people/{id}).
import type { DayReport, LivePerson } from './monitoring';
import type { NowState, TeamPerson } from './team';

export type Kind = 'productive' | 'neutral' | 'unproductive' | 'idle' | 'break';
export type TimelineItem = { at: string; from: 'crm' | 'attendance' | 'laptop'; text: string; minutes?: number; seconds?: number; source?: string | null };
export type PersonDay = {
  user: { id: number; name: string; department: string; job_title: string; manager: string | null; status: string };
  day: string; today: boolean; now: NowState | null; link: 'ok' | 'down' | 'not_set_up' | 'stale';
  sees: { attendance: boolean; work: boolean; tasks: boolean; screenshots: boolean };
  attendance: TeamPerson['attendance']; work: TeamPerson['work'];
  week: { total_hours: number; days: { day: string; state: string; check_in: string | null; check_out: string | null; hours: number; break_minutes: number }[] } | null;
  breaks: { start: string; end: string | null }[];
  lists: {
    more_leads: boolean; more_tasks: boolean;
    leads: { id: number; name: string; status: string; updated_at: string }[];
    tasks: { id: number; title: string; status: string; due_at: string | null; completed_at: string | null }[];
  } | null;
  laptop: {
    live: LivePerson | null; day: DayReport | null; kept: { activity_days: number; screenshots_days: number }; cut: boolean;
    locks: { id: number; closed_at: string; reopened_at: string | null; working_gap_min: number; kind?: string | null; message?: string | null; status: string; reason: string | null; reason_text: string | null; decision: string | null; comment: string | null; decided_at: string | null }[];
    alerts: { id: number; type: string; created_at: string; resolved_at: string | null }[];
  } | null;
  bar: { start: string; end: string; source: string | null; kind: string }[];
  timeline: TimelineItem[];
  timeline_page_size: number; // lines per page of the timeline (config/monitoring_link.ini)
};
type Segment = { from: number; to: number; kind: Kind };

const IST_MS = 5.5 * 3600_000; // India has one time zone and no summer time
const DAY_MIN = 1440;

/** Minutes after that day's midnight in India, kept inside the day. */
export function minuteOfDay(iso: string, day: string): number {
  const m = (Date.parse(iso) + IST_MS - Date.parse(`${day}T00:00:00Z`)) / 60_000;
  return Math.min(DAY_MIN, Math.max(0, m));
}

const kindOf = (k: string): Kind => (k === 'productive' || k === 'unproductive' || k === 'idle' ? k : 'neutral');

/** The day bar: apps and idle time (sites are inside the browser's own time), joined where they touch, breaks on top. */
export function segments(p: Pick<PersonDay, 'bar' | 'breaks' | 'day'>): Segment[] {
  const out: Segment[] = [];
  const rows = p.bar.filter((b) => b.source !== 'web')
    .map((b) => ({ from: minuteOfDay(b.start, p.day), to: minuteOfDay(b.end, p.day), kind: kindOf(b.kind) }))
    .filter((b) => b.to > b.from).sort((a, b) => a.from - b.from);
  for (const r of rows) {
    const last = out[out.length - 1];
    if (last && last.kind === r.kind && r.from - last.to <= 1) last.to = Math.max(last.to, r.to);
    else out.push(r);
  }
  const breaks = p.breaks.filter((b) => b.end !== null)
    .map((b): Segment => ({ from: minuteOfDay(b.start, p.day), to: minuteOfDay(b.end!, p.day), kind: 'break' })).filter((b) => b.to > b.from);
  return [...out, ...breaks];
}

/** The hours the bar shows: 9 to 18, wider when something happened outside. */
export function hoursShown(list: Segment[]): { from: number; to: number } {
  const from = Math.min(9 * 60, ...list.map((s) => s.from));
  const to = Math.max(18 * 60, ...list.map((s) => s.to));
  return { from: Math.floor(from / 60) * 60, to: Math.ceil(to / 60) * 60 };
}

/** "09:30" from minutes after midnight. */
export const clock = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(Math.floor(m % 60)).padStart(2, '0')}`;

/** A failed laptop part keeps the last one of the same person and day (`stale`), so the page and an open screenshot stay. */
export function keepLaptop(before: PersonDay | null, next: PersonDay): PersonDay {
  if (next.link !== 'down' || !before || before.day !== next.day || before.user.id !== next.user.id || !hasLaptop(before)) return next;
  const timeline = [...next.timeline, ...before.timeline.filter((i) => i.from === 'laptop')].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  return { ...next, link: 'stale', laptop: before.laptop, bar: before.bar, timeline };
}
export const hasLaptop = (p: Pick<PersonDay, 'link'>) => p.link === 'ok' || p.link === 'stale';

/** The address of one person's day; a past day is kept, today (null) is not written. */
export const personLink = (id: string | number | null, day: string | null = null) =>
  `/admin/monitoring?tab=person${id ? `&person=${id}` : ''}${day ? `&date=${day}` : ''}`;
/** The past day an address names, or null (= today) for none, today, a later day or nonsense. */
export function pastDay(date: string | null, today: string): string | null {
  if (!date || !/^\d{4}-\d{2}-\d{2}$/.test(date) || Number.isNaN(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date) return null;
  return date < today ? date : null;
}

/** Are this day's screenshots already deleted? */
export function shotsGone(day: string, today: string, keptDays: number): boolean {
  return (Date.parse(today) - Date.parse(day)) / 86_400_000 > keptDays;
}
