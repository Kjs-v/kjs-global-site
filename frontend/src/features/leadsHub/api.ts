// The Leads page (one page since 13 Dec): what /admin/leads-hub sends and takes, and the filters in the address.

export type HubRow = {
  key: string; // "person:12" (a buyer: all their enquiries) or "record:7"
  enquiries: number; // how many enquiries this buyer sent (1 for a record)
  source: string; // the newest enquiry's source; for a record '' (imported) or 'lead_agent' (sent by the lead platform)
  kind: 'lead' | 'record';
  id: number;
  name: string;
  company: string;
  email: string;
  phone: string;
  country: string;
  category: string;
  status: string;
  result: string;
  person_id: number | null;
  person: string | null;
  created_at: string;
};
export type HubPage = { rows: HubRow[]; total: number };
export type HubPerson = { id: number; name: string; records: boolean; on_leave: boolean };
export type Given = { user_id: number; name: string; leads: number; records: number; ticket_id: number | null };
export type AssignResult = { given: Given[]; skipped: number; not_given: number };

export type HubFilters = {
  source: string; kind: string; state: string; result: string; category: string; country: string; person: string; q: string;
  date_from: string; date_to: string; order: 'new' | 'old';
};
export const NO_FILTERS: HubFilters = {
  source: '', kind: '', state: '', result: '*', category: '', country: '', person: '', q: '', date_from: '', date_to: '', order: 'new',
};
/** The source chips: '' = all (and imported records), the next three only enquiries from there, lead_agent only the
 *  records the KJS lead platform sent (shown to people who see records and the lead_agent area). */
export const SOURCES: [string, string][] = [
  ['', 'All'], ['website', 'Website'], ['koko', 'Koko'], ['internal', 'Internal'], ['lead_agent', 'Lead agent'],
];
/** The filters kept behind "More filters" (search, source and state are always on screen). */
export const MORE: (keyof HubFilters)[] = ['category', 'country', 'person', 'result', 'date_from', 'date_to', 'kind', 'order'];

/** The filters from the page address (?source=koko&state=unassigned): a link or a reload shows the same list.
 *  Anything unknown or malformed falls back to "no filter". */
export function filtersFrom(q: URLSearchParams): HubFilters {
  const f: HubFilters = { ...NO_FILTERS };
  for (const k of Object.keys(NO_FILTERS) as (keyof HubFilters)[]) {
    const v = q.get(k);
    if (v === null) continue;
    if (k === 'order') f.order = v === 'old' ? 'old' : 'new';
    else if (k === 'source') f.source = SOURCES.some(([s]) => s === v) ? v : '';
    else if (k === 'date_from' || k === 'date_to') f[k] = /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : '';
    else if (k === 'state') f.state = ['unassigned', 'assigned', 'closed'].includes(v) ? v : '';
    else if (k === 'kind') f.kind = ['lead', 'record'].includes(v) ? v : '';
    else if (k === 'person') f.person = /^[1-9]\d{0,9}$/.test(v) ? v : '';
    else if (k === 'q') f.q = v.slice(0, 100);
    else f[k] = v.slice(0, 80); // category, country, result: the server takes at most 80 (40 for a result)
  }
  return f;
}

/** The address for these filters: only what differs from "no filter", so a plain /employee/leads stays plain. */
export function filtersQuery(f: HubFilters): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f) as [keyof HubFilters, string][]) if (v !== NO_FILTERS[k]) p.set(k, v);
  const s = p.toString();
  return s ? `?${s}` : '';
}

/** How many of the "More filters" are in use (the number on the button). */
export const moreInUse = (f: HubFilters) => MORE.filter((k) => f[k] !== NO_FILTERS[k]).length;

/** Query string for the list / the download. result '*' = any, '' = no result yet. */
export function hubParams(f: HubFilters, extra: Record<string, string> = {}): URLSearchParams {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) {
    if (k === 'result') { if (v !== '*') p.set(k, v); }
    else if (v) p.set(k, v);
  }
  for (const [k, v] of Object.entries(extra)) p.set(k, v);
  return p;
}

/** Each person's share: the typed numbers, or evenly turn by turn when none is typed (as the server does). */
export function shares(free: number, counts: (number | null)[]): number[] {
  if (!counts.length) return [];
  if (counts.every((c) => c === null)) {
    return counts.map((_, i) => Math.floor(free / counts.length) + (i < free % counts.length ? 1 : 0));
  }
  let left = free;
  return counts.map((c) => { const n = Math.min(c ?? 0, left); left -= n; return n; });
}
