// The leads page (plan E): what /admin/leads-hub sends and takes.

export type HubRow = {
  key: string; // "person:12" (a buyer: all their enquiries) or "record:7"
  enquiries: number; // how many enquiries this buyer sent (1 for a record)
  source: string; // the newest enquiry's source ('' for a record)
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
  kind: string; state: string; result: string; category: string; country: string; person: string; q: string;
  date_from: string; date_to: string; order: 'new' | 'old';
};
export const NO_FILTERS: HubFilters = {
  kind: '', state: '', result: '*', category: '', country: '', person: '', q: '', date_from: '', date_to: '', order: 'new',
};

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
