// Leads list (LeadsTable on My day): the numbers above the list. Leads have no timers: tickets carry the deadlines.
// Plain function (no React), so it is unit-tested (tests/tickets-leads.test.mjs).
import type { Lead } from './api';

export type LeadSummary = { open: number; fresh: number; closed: number };

/** How many leads in this list are open (not closed), new and closed. */
export function leadSummary(leads: readonly Pick<Lead, 'status'>[]): LeadSummary {
  const out: LeadSummary = { open: 0, fresh: 0, closed: 0 };
  for (const l of leads) {
    if (l.status === 'closed') { out.closed++; continue; }
    out.open++;
    if (l.status === 'new') out.fresh++;
  }
  return out;
}
