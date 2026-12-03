// Employee Monitoring > One employee > Open apps and tabs: one line per site or program (the page draws them).
// Backend: app/services/monitoring_person_service.py (GET /monitoring/people/{id}/open-items).
import { minutes } from './monitoring';
import type { TimelineItem } from './person';

export type OpenItem = {
  kind: 'window' | 'tab' | 'program'; app_name: string | null; title: string | null; domain: string | null; url: string | null;
  system: boolean; sound_sec: number; started_at: string; ended_at: string;
};
export type OpenGroup = {
  key: string; kind: OpenItem['kind']; name: string; system: boolean; first: string; last: string;
  openMin: number; usedMin: number | null; soundMin: number; items: OpenItem[];
};

/** Length of the union, in minutes: two tabs of one site at the same time count once. */
function union(spans: [number, number][]): number {
  let total = 0;
  let end = -Infinity;
  for (const [a, b] of [...spans].sort((x, y) => x[0] - y[0])) {
    if (b <= end) continue;
    total += b - Math.max(a, end);
    end = b;
  }
  return total / 60_000;
}

/** The longest open first. "Used" comes from the timeline (exact seconds), never from what was merely open. It is the whole
 *  day's, so without a timeline (while searching) there is none; nor for a program without a window, or without a name. */
export function groupItems(items: OpenItem[], timeline: TimelineItem[] | null): OpenGroup[] {
  const used = new Map<string, [number, number][]>();
  for (const t of timeline ?? []) {
    if (t.from !== 'laptop') continue;
    const key = `${t.source === 'web' ? 'tab' : 'app'} ${t.text.toLowerCase()}`;
    const start = Date.parse(t.at);
    const list = used.get(key) ?? [];
    list.push([start, start + (t.seconds ?? 0) * 1000]);
    used.set(key, list);
  }
  const groups = new Map<string, OpenItem[]>();
  for (const i of items) {
    const key = `${i.kind} ${nameOf(i).toLowerCase()}`;
    const g = groups.get(key);
    if (g) g.push(i);
    else groups.set(key, [i]);
  }
  return [...groups].map(([key, list]): OpenGroup => {
    const starts = list.map((i) => Date.parse(i.started_at));
    const ends = list.map((i) => Date.parse(i.ended_at));
    const openMin = union(list.map((_, n) => [starts[n], ends[n]]));
    const { kind } = list[0];
    const named = kind === 'tab' ? list[0].domain : list[0].app_name;
    return {
      key, kind, name: nameOf(list[0]), system: list.every((i) => i.system),
      first: new Date(starts.reduce((a, b) => Math.min(a, b))).toISOString(), last: new Date(ends.reduce((a, b) => Math.max(a, b))).toISOString(),
      openMin, usedMin: !timeline || !named || kind === 'program' || unknowable(named) ? null : union(used.get(`${kind === 'tab' ? 'tab' : 'app'} ${named.toLowerCase()}`) ?? []),
      soundMin: Math.min(openMin, list.reduce((s, i) => s + i.sound_sec, 0) / 60), // tabs can play together
      items: [...list].sort((a, b) => Date.parse(b.started_at) - Date.parse(a.started_at)),
    };
  }).sort((a, b) => b.openMin - a.openMin || a.name.localeCompare(b.name));
}

/** "(local file)" and "(browser page)": no web time is recorded for them, so their use is not known (and not 0). */
const unknowable = (name: string) => name.startsWith('(');

/** Minutes to read: something short is never shown as none. */
export const short = (m: number) => (m > 0 && m < 0.5 ? '<1 min' : minutes(m));

const IST = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata', hourCycle: 'h23' });
/** The time in India; what runs to the end of that day ends at 24:00, not 00:00. */
export function clockOf(iso: string, day: string, isEnd: boolean): string {
  const midnight = Date.parse(`${day}T00:00:00+05:30`) + 86_400_000;
  return isEnd && Date.parse(iso) >= midnight ? '24:00' : IST.format(new Date(iso));
}

const nameOf = (i: OpenItem) => (i.kind === 'tab' ? i.domain : i.app_name) || 'Unknown';

/** Which screen a screenshot shows; nothing to say with one monitor. */
export function screenName(s: { monitor?: number | null; monitor_count: number }): string {
  if (s.monitor_count < 2) return '';
  return s.monitor ? `screen ${s.monitor} of ${s.monitor_count}` : `${s.monitor_count} screens`;
}
