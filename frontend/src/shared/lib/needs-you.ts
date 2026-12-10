// Admin overview, "Needs you": the things waiting for this person, most urgent first. Plain function (no React),
// unit-tested (tests/lib.test.mjs). A count the person may not see is null and never listed.

export type NeedItem = { key: string; label: string; count: number; more: boolean; href: string; tone: 'bad' | 'warn' | 'info' };

export function needsYou(n: {
  overdueLeads: number | null; overdueFull?: boolean; // full = the first page was full: there may be more
  approvals: number | null; newLeads: number | null;
}, links: { leads: string; approvals: string }): NeedItem[] {
  const out: NeedItem[] = [];
  const add = (key: string, count: number | null, one: string, many: string, href: string, tone: NeedItem['tone'], more = false) => {
    if (!count || count < 0) return;
    out.push({ key, count, more, href, tone, label: count === 1 ? one : many });
  };
  add('overdue', n.overdueLeads, 'lead is overdue', 'leads are overdue', `${links.leads}?sla=overdue`, 'bad', !!n.overdueFull);
  add('approvals', n.approvals, 'thing waits for your approval', 'things wait for your approval', links.approvals, 'warn');
  add('new', n.newLeads, 'new lead not contacted yet', 'new leads not contacted yet', `${links.leads}?status=new`, 'info');
  return out;
}

/** "just now", "5 min ago", "3 h ago", "2 days ago" (a time in the future, from a clock that is off: "just now"). */
export function ago(iso: string, now: number): string {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return '';
  const min = Math.floor((now - t) / 60_000);
  if (min < 1) return 'just now';
  if (min < 60) return `${min} min ago`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} h ago`;
  const d = Math.floor(h / 24);
  return d === 1 ? 'yesterday' : `${d} days ago`;
}
