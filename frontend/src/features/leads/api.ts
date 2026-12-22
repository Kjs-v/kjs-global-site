// Leads: enquiries, contacts and notes the API sends (Lead Management).

import { api } from '@/shared/lib/api';

export type Lead = {
  extra?: Record<string, string>; // "Extra Info": file columns we have no field for, kept by choice
  id: number; source: string; name: string; company: string; email: string; phone: string; country: string;
  display_name: string; // what to show: the name, else the company, the phone's last digits, the email or "No name"
  buyer_type: string; quantity: string; message: string; chat_summary: string; source_page: string;
  status: 'new' | 'contacted' | 'closed'; product_name: string | null; category_name: string | null; created_at: string;
  assigned_to: number | null; owner_name: string | null; responded_at: string | null; resolved_at: string | null;
  outcome: string; note_count: number;
  updated_at: string | null; created_by_name: string | null;
  moved_to?: string | null; // typed in, but the buyer is with a colleague: the lead went to them (their name)
};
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
