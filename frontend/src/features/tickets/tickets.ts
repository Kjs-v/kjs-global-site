// Tickets: the types the server sends and small helpers (no imports, so tests load this file as is).

export type Status = { key: string; done?: boolean };
export type Severity = { key: string; respond_hours: number | null; resolve_hours: number | null; p1?: boolean }; // null: no SLA
export type Project = { key: string; subs?: string[] };
export type TicketSettings = {
  version: number; prefix: string; terms: Record<string, string>; statuses: Status[]; severities: Severity[];
  types: { key: string }[]; projects: Project[]; hidden_tabs: string[];
  auto_assign: { enabled: boolean; after_minutes: number }; p1_alert_user_ids: number[];
  report: { assignee_ids: number[]; kind: string; project: string; severity: string };
};
export type PersonRef = { id: number; name: string };
export type Ticket = {
  id: number; number: number; label: string; title: string; description: string; status: string; severity: string;
  kind: string; project: string; sub_project: string | null; escalated: boolean; parent_id: number | null; source: string;
  created_at: string; updated_at: string; created_by: PersonRef | null; assignees: PersonRef[];
  first_response_at: string | null; done_at: string | null; response_due: string | null; resolution_due: string | null;
};
export type TicketCounts = { open: number; breached: number; unassigned: number; mine: number; by_status: Record<string, number> };
export type TicketPage = { items: Ticket[]; total: number; page: number; size: number; counts: TicketCounts };

export type TicketFilter = {
  q: string; status: string[]; severity: string[]; kind: string[]; project: string[]; assignee: number[];
  date_from: string; date_to: string; escalated: '' | 'true' | 'false'; sort: string; desc: boolean; page: number; size: number;
};
export const EMPTY_FILTER: TicketFilter = {
  q: '', status: [], severity: [], kind: [], project: [], assignee: [], date_from: '', date_to: '', escalated: '',
  sort: 'created', desc: true, page: 1, size: 25,
};

/** A word as the super admin renamed it (Settings > Ticket settings), or the word itself. */
export function word(settings: Pick<TicketSettings, 'terms'> | null | undefined, w: string): string {
  const t = settings?.terms?.[w];
  return typeof t === 'string' && t.trim() ? t : w;
}

/** The list's query string: lists become repeated keys (status=New&status=Open), empty values are left out. */
export function ticketQuery(f: TicketFilter): string {
  const qs = new URLSearchParams();
  if (f.q.trim()) qs.set('q', f.q.trim());
  for (const k of ['status', 'severity', 'kind', 'project', 'assignee'] as const) for (const v of f[k]) qs.append(k, String(v));
  if (f.date_from) qs.set('date_from', f.date_from);
  if (f.date_to) qs.set('date_to', f.date_to);
  if (f.escalated) qs.set('escalated', f.escalated);
  qs.set('sort', f.sort);
  qs.set('desc', String(f.desc));
  qs.set('page', String(f.page));
  qs.set('size', String(f.size));
  return qs.toString();
}

/** Clicking a column: the same column flips the direction, another one sorts by it (newest/biggest first). */
export function nextSort(f: TicketFilter, column: string): TicketFilter {
  return f.sort === column ? { ...f, desc: !f.desc, page: 1 } : { ...f, sort: column, desc: true, page: 1 };
}

/** Is the ticket in a "done" status (the list marks it, the tiles don't count it). */
export function isDone(settings: Pick<TicketSettings, 'statuses'> | null | undefined, status: string): boolean {
  return Boolean(settings?.statuses.find((s) => s.key === status)?.done);
}

/** SLA: 'met' (done in time), 'breached' (late, open or done), 'due' (open, still in time), or null (no SLA). */
export function slaState(due: string | null, doneAt: string | null, now = Date.now()): 'met' | 'breached' | 'due' | null {
  if (!due) return null;
  const end = Date.parse(due);
  if (doneAt) return Date.parse(doneAt) <= end ? 'met' : 'breached';
  return now > end ? 'breached' : 'due';
}

/** Words in a text (the title and description need a minimum, config/tickets.ini). */
export function countWords(text: string): number {
  return text.split(/\s+/).filter(Boolean).length;
}

export function toggle<T>(list: T[], v: T): T[] {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
}
