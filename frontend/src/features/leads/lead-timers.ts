// Leads list (LeadsTable): the numbers above the list and the reply-timer ring on each open lead.
// Plain functions (no React), so they are unit-tested (tests/lib.test.mjs).
import type { Lead } from './api';

export type LeadSummary = { open: number; fresh: number; dueSoon: number; overdue: number; closed: number };

/** How many leads in this list are new, due soon, overdue, closed (open = not closed). */
export function leadSummary(leads: readonly Lead[]): LeadSummary {
  const out: LeadSummary = { open: 0, fresh: 0, dueSoon: 0, overdue: 0, closed: 0 };
  for (const l of leads) {
    if (l.status === 'closed') { out.closed++; continue; }
    out.open++;
    if (l.status === 'new') out.fresh++;
    if (l.sla_state === 'due_soon') out.dueSoon++;
    if (l.sla_state === 'overdue') out.overdue++;
  }
  return out;
}

/** The ring's share: the server's own figure (working minutes, from the reopen for a reopened lead) when it sent
 * one, else timerShare's rough clock-time guess (an older server). Always 0 to 1; null = no ring. */
export function ringShare(lead: Pick<Lead, 'status' | 'created_at' | 'respond_due_at' | 'resolve_due_at' | 'timer_used'>, now: number): number | null {
  if (lead.status === 'closed') return null;
  const t = lead.timer_used;
  if (typeof t === 'number' && Number.isFinite(t)) return Math.min(1, Math.max(0, t));
  return timerShare(lead, now);
}

/** How much of the lead's current timer is used, 0 to 1: a new lead's "respond" time, then its "close" time
 * (both counted from when it came in, as the server does). null = no ring (closed, or no deadline sent).
 * A rough share of the time: the deadline itself is worked out by the server in working hours. */
export function timerShare(lead: Pick<Lead, 'status' | 'created_at' | 'respond_due_at' | 'resolve_due_at'>, now: number): number | null {
  if (lead.status === 'closed') return null;
  const due = lead.status === 'new' ? lead.respond_due_at : lead.resolve_due_at;
  if (!due) return null;
  const start = Date.parse(lead.created_at), end = Date.parse(due);
  if (Number.isNaN(start) || Number.isNaN(end)) return null;
  if (end <= start) return 1;
  return Math.min(1, Math.max(0, (now - start) / (end - start)));
}
