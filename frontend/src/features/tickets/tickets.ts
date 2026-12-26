// Tickets: the types the server sends and small helpers (no imports, so tests load this file as is).

export type Status = { key: string; done?: boolean; pause?: boolean };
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
  kind: string; project: string; sub_project: string | null; escalated: boolean; parent_id: number | null; source: string; page_path: string | null;
  created_at: string; updated_at: string; created_by: PersonRef | null;
  assignee: PersonRef | null; // the one person on it now (null: unassigned)
  members: PersonRef[]; // everyone linked to it (past assignees, people added by hand, and the assignee)
  first_response_at: string | null; done_at: string | null; response_due: string | null; resolution_due: string | null;
  on_hold?: boolean; // in a status that pauses the SLA (On hold, Waiting for reply)
  can_decide_files?: boolean; // only on GET /tickets/{id}: may approve this ticket's file delete requests
  unread_comments?: number; // only on GET /tickets/{id}: new comments from others since I last opened the Comments tab (its badge)
};
type TicketCounts = { open: number; breached: number; unassigned: number; mine: number; by_status: Record<string, number> };
export type TicketPage = { items: Ticket[]; total: number; page: number; size: number; counts: TicketCounts };

export type TicketFilter = {
  q: string; status: string[]; severity: string[]; kind: string[]; project: string[]; assignee: number[];
  date_from: string; date_to: string; escalated: '' | 'true' | 'false'; sort: string; desc: boolean; page: number; size: number;
};
export const EMPTY_FILTER: TicketFilter = {
  q: '', status: [], severity: [], kind: [], project: [], assignee: [], date_from: '', date_to: '', escalated: '',
  // 'number' is the order tickets were raised in (same as created), and the Ticket column sorts by it, so its
  // arrow shows from the start and the first click there flips to oldest first. 20 a page (agreed 17 Dec).
  sort: 'number', desc: true, page: 1, size: 20,
};

/** Columns whose first click sorts smallest first: the soonest due time on top. For Response SLA the server also
 *  puts tickets already answered after the ones still waiting (their clock has stopped). */
const ASC_FIRST = new Set(['response_due', 'resolution_due']);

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

/** Clicking a column: the same column flips the direction, another one sorts by it (newest/biggest first; the
 *  SLA columns soonest due first). */
export function nextSort(f: TicketFilter, column: string): TicketFilter {
  return f.sort === column ? { ...f, desc: !f.desc, page: 1 } : { ...f, sort: column, desc: !ASC_FIRST.has(column), page: 1 };
}

/** Is the ticket in a "done" status (the list marks it, the tiles don't count it). */
export function isDone(settings: Pick<TicketSettings, 'statuses'> | null | undefined, status: string): boolean {
  return Boolean(settings?.statuses.find((s) => s.key === status)?.done);
}

/** The colour of a status chip. The look of each one (light and dark) is in app/globals.css (.status-<colour>). */
export type StatusColor = 'blue' | 'amber' | 'rose' | 'teal' | 'green' | 'dark';
const STATUS_COLORS: Record<string, StatusColor> = {
  open: 'blue', 'in progress': 'amber', 'on hold': 'rose', 'waiting for reply': 'teal', resolved: 'green', closed: 'dark',
};

/** A status's colour: the six usual statuses by name; one the super admin renamed or added by what it does
 *  (finished green, the first one blue, pauses the SLA rose, anything else amber). */
export function statusColor(settings: Pick<TicketSettings, 'statuses'> | null | undefined, status: string): StatusColor {
  const named = STATUS_COLORS[status.trim().toLowerCase()];
  if (named) return named;
  const list = settings?.statuses ?? [];
  const i = list.findIndex((s) => s.key === status);
  if (i < 0) return 'amber';
  if (list[i].done) return 'green';
  if (i === 0) return 'blue';
  return list[i].pause ? 'rose' : 'amber';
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

export type TicketEvent = {
  id: number; kind: string; detail: Record<string, unknown>; reason: string | null;
  actor: PersonRef | null; names: Record<string, string>; created_at: string;
};
/** The fields a change may send (only the ones sent change; sub_project null clears it). */
export type TicketChange = Partial<Pick<Ticket, 'title' | 'description' | 'status' | 'severity' | 'kind' | 'project' | 'escalated'>> & {
  sub_project?: string | null;
  assignee_id?: number | null; // a person, or null to unassign (left out: no change)
  add_members?: number[]; remove_members?: number[];
};

const FIELD_WORDS: Record<string, string> = {
  title: 'Title', description: 'Description', status: 'Status', severity: 'Severity', kind: 'Type', project: 'Project',
  sub_project: 'Sub project', escalated: 'Escalated',
};

/** One Activity line in words ("changed Status from New to Open"); renamed words go through `w`. */
export function eventText(e: Pick<TicketEvent, 'kind' | 'detail' | 'names'>, w: (x: string) => string = (x) => x, prefix = ''): string {
  const d = e.detail ?? {};
  const v = (x: unknown) => (x === null || x === undefined || x === '' ? '—' : typeof x === 'boolean' ? (x ? 'yes' : 'no') : w(String(x)));
  const who = (ids: unknown) => (Array.isArray(ids) ? ids.map((i) => e.names?.[String(i)] || `#${i}`).join(', ') : '');
  if (e.kind === 'created') return 'raised the ticket';
  if (e.kind === 'deleted') return 'deleted the ticket';
  if (e.kind === 'p1_alert') return 'sent the P1 alert';
  if (e.kind === 'escalated' && d.system === true) return 'escalated it (past its resolution time)';
  if (e.kind === 'assignee') {
    const name = (x: unknown) => (typeof x === 'number' ? e.names?.[String(x)] || `#${x}` : '');
    if (d.to == null) return `unassigned ${name(d.from) || 'it'}`;
    return d.from == null ? `assigned it to ${name(d.to)}` : `reassigned it from ${name(d.from)} to ${name(d.to)}`;
  }
  if (e.kind === 'members') {
    const parts = [];
    if (Array.isArray(d.added) && d.added.length) parts.push(`added ${who(d.added)}`);
    if (Array.isArray(d.removed) && d.removed.length) parts.push(`removed ${who(d.removed)}`);
    return `${w('Members')}: ${parts.join('; ') || 'no change'}`;
  }
  if (e.kind === 'assignees') { // rows from before one assignee (17 Dec)
    const parts = [];
    if (Array.isArray(d.added) && d.added.length) parts.push(`added ${who(d.added)}`);
    if (Array.isArray(d.removed) && d.removed.length) parts.push(`removed ${who(d.removed)}`);
    return `${w('Assignees')}: ${parts.join('; ') || 'no change'}`;
  }
  const num = (x: unknown) => (typeof x === 'number' ? `${prefix}${x}` : 'a ticket');
  if (e.kind === 'link' || e.kind === 'unlink') {
    const how = w(LINK_WORDS[d.kind as LinkKind] ?? 'Relates to').toLowerCase();
    return `${e.kind === 'link' ? 'linked' : 'unlinked'}: ${how} ${num(d.number)}`;
  }
  if (e.kind === 'sub_ticket') return `added sub-ticket ${num(d.number)}`;
  if (e.kind === 'title' || e.kind === 'description') return `changed the ${w(FIELD_WORDS[e.kind]).toLowerCase()}`;
  if (e.kind in FIELD_WORDS) return `changed ${w(FIELD_WORDS[e.kind])} from ${v(d.from)} to ${v(d.to)}`;
  return e.kind;
}

export type TicketComment = { id: number; body: string; author: PersonRef | null; edited: boolean; created_at: string; updated_at: string };

/** The "@na" being typed at the cursor (for the mention list), or null when the cursor isn't in a mention. */
export function mentionAt(text: string, cursor: number): { start: number; query: string } | null {
  const before = text.slice(0, cursor);
  const m = /(^|\s)@([^\s@]{0,30})$/.exec(before);
  return m ? { start: cursor - m[2].length - 1, query: m[2] } : null;
}

/** People still mentioned when sending: their whole "@Name" is still in the text (not just the start of a longer
 *  name: "@Asha Rao" doesn't keep "Asha"). Longer names are matched first and taken out of the text. */
export function keptMentions(text: string, picked: PersonRef[]): number[] {
  let rest = text;
  const kept = new Set<number>();
  for (const p of [...picked].sort((a, b) => b.name.length - a.name.length)) {
    const at = new RegExp(`@${p.name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?=$|[\\s.,!?;:)])`, 'g');
    if (at.test(rest)) {
      kept.add(p.id);
      rest = rest.replace(at, ' ');
    }
  }
  return [...kept];
}

export type LinkKind = 'blocks' | 'blocked_by' | 'relates';
export type TicketLinkRow = { other_id: number; label: string; title: string; status: string; kind: LinkKind; created_at: string };
export type LinkMessage = { id: number; body: string; author: PersonRef | null; created_at: string };
export const LINK_WORDS: Record<LinkKind, string> = { blocks: 'Blocks', blocked_by: 'Blocked by', relates: 'Relates to' };

/** Where the linked tickets sit around this one in the picture: evenly on a circle, the first one on top. */
export function ringPoints(n: number, cx: number, cy: number, r: number): { x: number; y: number }[] {
  return Array.from({ length: n }, (_, i) => {
    const a = -Math.PI / 2 + (2 * Math.PI * i) / Math.max(n, 1);
    return { x: Math.round(cx + r * Math.cos(a)), y: Math.round(cy + r * Math.sin(a)) };
  });
}

// ---------- Settings page (super admin) ----------

/** The panel tabs the super admin may hide (Details always shows). */
export const HIDEABLE_TABS = ['Comments', 'Files', 'Links', 'Sub-tickets', 'Activity'] as const;

/** A list with item i moved one place up (-1) or down (+1); unchanged at the ends. */
export function moveItem<T>(list: T[], i: number, by: -1 | 1): T[] {
  const j = i + by;
  if (i < 0 || i >= list.length || j < 0 || j >= list.length) return list;
  const out = [...list];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}

/** "Leads, Chat ,, Leads" -> ["Leads", "Chat"]: sub projects typed as one comma list (empty and repeats dropped). */
export function subsFromText(text: string): string[] {
  const out: string[] = [];
  for (const raw of text.split(',')) {
    const s = raw.split(/\s+/).filter(Boolean).join(' ');
    if (s && !out.some((x) => x.toLowerCase() === s.toLowerCase())) out.push(s);
  }
  return out;
}

/** The server's "which values are still on tickets" answer as one line per list, e.g. "Severities: Low". */
export function inUseLines(details: unknown): string[] {
  if (!details || typeof details !== 'object') return [];
  const names: Record<string, string> = {
    statuses: 'Statuses', severities: 'Severities', types: 'Types', projects: 'Projects', sub_projects: 'Sub projects',
    paused: 'Pauses SLA changed',
  };
  return Object.entries(details as Record<string, unknown>)
    .filter(([, v]) => Array.isArray(v) && v.length)
    .map(([k, v]) => `${names[k] ?? k}: ${(v as unknown[]).map(String).join(', ')}`);
}

// ---------- List (Tasks & Track redesign, 13 Dec 2026) ----------

/** Two letters for a person's circle: first and last word ("Asha Rao" -> "AR"), or the first two of one word. */
export function initials(name: string): string {
  const w = name.split(/\s+/).filter(Boolean);
  if (!w.length) return '?';
  const pick = w.length > 1 ? [...w[0]][0] + [...w[w.length - 1]][0] : [...w[0]].slice(0, 2).join('');
  return pick.toUpperCase();
}

/** A length of time in short words: "40m", "3h 40m", "18h", "1 day", "4 days" (never below 1m). */
export function spanText(ms: number): string {
  const m = Math.max(1, Math.round(Math.abs(ms) / 60000));
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${h}h ${m % 60}m` : `${h}h`;
  const d = Math.floor(h / 24);
  return d === 1 ? '1 day' : `${d} days`;
}

/** One SLA cell of the list: the state (for its colour) and the words. `end` is when the clock stopped (the first
 *  response, or the ticket being done); null while it still runs. No due time: no SLA (null). */
export function slaCell(due: string | null, end: string | null, now = Date.now()): { state: 'met' | 'breached' | 'due'; text: string } | null {
  if (!due || Number.isNaN(Date.parse(due)) || (end && Number.isNaN(Date.parse(end)))) return null; // a bad date: no cell, never "NaN"
  const state = slaState(due, end, now);
  if (!state) return null;
  const late = (end ? Date.parse(end) : now) - Date.parse(due);
  if (state === 'met') return { state, text: 'Met on time' };
  if (state === 'breached') return { state, text: `Late by ${spanText(late)}` };
  return { state, text: `Due in ${spanText(-late)}` };
}

// ---------- Panel (Tasks & Track redesign, 13 Dec 2026) ----------

/** The panel's widths from config/tickets.ini (sent with /auth/me), made safe: whole numbers 30 to 100 in order. */
export function panelWidths(limits?: { ticket_panel_width?: number; ticket_panel_width_min?: number; ticket_panel_width_max?: number }) {
  const n = (v: unknown, d: number) => (typeof v === 'number' && Number.isFinite(v) ? Math.min(100, Math.max(30, Math.round(v))) : d);
  const min = n(limits?.ticket_panel_width_min, 40);
  const max = Math.max(min, n(limits?.ticket_panel_width_max, 95));
  return { min, max, start: Math.min(max, Math.max(min, n(limits?.ticket_panel_width, 70))) };
}

/** A width kept between the smallest and largest; anything not a number gives the opening width. */
export function clampWidth(v: unknown, w: { min: number; max: number; start: number }): number {
  const x = typeof v === 'number' ? v : typeof v === 'string' && v.trim() ? Number(v) : NaN;
  return Number.isFinite(x) ? Math.min(w.max, Math.max(w.min, Math.round(x))) : w.start;
}

/** Dragging the panel's left edge: the pointer's place on the screen as the panel's width (parts of 100). */
export function widthAt(clientX: number, screenWidth: number): number {
  return screenWidth > 0 ? ((screenWidth - clientX) / screenWidth) * 100 : 100;
}

export type SlaCell = { state: 'met' | 'breached' | 'due' | 'none'; text: string; due: string };
/** Both SLA cells of a ticket, the same in the list and the panel. Response: only a reply from someone other than
 *  the raiser meets it (the server's rule); a ticket done with no reply says "No reply", never "Met".
 *  On hold (decided 26 Dec 2026): the response shows as met while the hold lasts, even if it was already late. Only
 *  the words change: the real times stay saved, so its real result shows again when the hold ends. */
export function ticketSla(
  t: Pick<Ticket, 'response_due' | 'resolution_due' | 'first_response_at' | 'done_at' | 'on_hold'>, now = Date.now(),
): { response: SlaCell | null; resolution: SlaCell | null } {
  const cell = (due: string | null, end: string | null): SlaCell | null => {
    const c = slaCell(due, end, now);
    return c && due ? { ...c, due } : null;
  };
  const noReply = !t.first_response_at && t.done_at && t.response_due && !Number.isNaN(Date.parse(t.response_due));
  const response = cell(t.response_due, t.first_response_at);
  if (t.on_hold && response) return { response: { ...response, state: 'met', text: 'Met on time' }, resolution: cell(t.resolution_due, t.done_at) };
  return {
    response: noReply ? { state: 'none', text: 'No reply', due: t.response_due as string } : response,
    resolution: cell(t.resolution_due, t.done_at),
  };
}

/** The Comments badge: request n (a ticket load or "seen", numbered as sent) may show its count only if no newer
 *  request's count is already on screen. Remembers n when it may. */
export function newest(order: { shown: number }, n: number): boolean {
  if (n < order.shown) return false;
  order.shown = n;
  return true;
}
