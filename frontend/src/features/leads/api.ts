// Leads: enquiries, contacts and notes the API sends (Lead Management).

import { api } from '@/shared/lib/api';

export type Lead = {
  extra?: Record<string, string>; // "Extra Info": file columns we have no field for, kept by choice
  id: number; source: string; name: string; company: string; email: string; phone: string; country: string;
  buyer_type: string; quantity: string; message: string; chat_summary: string; source_page: string;
  status: 'new' | 'contacted' | 'closed'; product_name: string | null; category_name: string | null; created_at: string;
  assigned_to: number | null; owner_name: string | null; responded_at: string | null; resolved_at: string | null;
  outcome: string; note_count: number; sla_state: 'ok' | 'due_soon' | 'overdue' | 'done'; sla_label: string;
  updated_at: string | null; created_by_name: string | null;
  moved_to?: string | null; // typed in, but the buyer is with a colleague: the lead went to them (their name)
  respond_due_at?: string | null; resolve_due_at?: string | null; // SLA deadlines (config/sla.ini, working hours)
  timer_used?: number | null; // 0..1 of the current timer used, in working minutes (the server's sla()); null: closed
};
/** One person who sent enquiries (Lead Management > Contacts). `lead_id` = their newest enquiry. */
export type Contact = { lead_id: number; name: string; email: string; phone: string; active: number; inactive: number; total: number; last_at: string };
/** A work ticket this enquiry is on: deadlines and reminders run there (13 Dec), open ones first. */
export type LeadTicket = { id: number; label: string; title: string; open: boolean; with: string | null };
export type ContactDetail = { lead: Lead; enquiries: Lead[]; tickets: LeadTicket[] };
export type LeadNote = { id: number; kind: string; text: string; user_name: string; created_at: string };

/** The first `pages` pages of a lead list, joined (newest first, no lead twice). `full`: the last page came back
 *  full, so there may be more ("Load more"). Re-reading every shown page keeps a refresh up to date. */
export async function leadPages(path: string, qs: URLSearchParams, pages: number, size: number): Promise<{ rows: Lead[]; full: boolean }> {
  const all = await Promise.all(Array.from({ length: pages }, (_, i) => {
    const q = new URLSearchParams(qs);
    if (i) q.set('offset', String(i * size));
    return api<Lead[]>(`${path}?${q}`);
  }));
  const seen = new Set<number>();
  const rows = all.flat().filter((l) => !seen.has(l.id) && seen.add(l.id));
  return { rows, full: all[all.length - 1].length >= size };
}
