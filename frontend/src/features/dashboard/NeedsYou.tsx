'use client';
import Link from 'next/link';
import { Card } from '@/shared/ui/ui';
import { needsYou } from '@/shared/lib/needs-you';
import { HERE } from './here';

/** "Needs you": approvals waiting, new leads not contacted, most urgent first (shared/lib/needs-you).
 * The counts come with the overview's numbers (/admin/stats), so they refresh with them; null (may not see every
 * lead) is left out, never shown as 0. */
export default function NeedsYou({ waiting, newLeads, leadsHref }: { waiting: number; newLeads: number | null; leadsHref: string }) {
  const items = needsYou({ approvals: waiting, newLeads },
    { leads: leadsHref, approvals: `${HERE}?open=approvals` });
  const dot = { bad: 'bg-red-500', warn: 'bg-amber-500', info: 'bg-sky-500' } as const;
  return (
    <Card title="Needs you" sub="What is waiting, most urgent first">
      {items.length === 0 ? <p className="text-sm text-portal-muted">Nothing needs you right now.</p> : (
        <ul className="divide-y divide-portal-line-soft">
          {items.map((i) => (
            <li key={i.key}>
              <Link href={i.href} className="flex items-center gap-3 rounded-lg px-1 py-2.5 text-sm text-portal-text hover:bg-portal-bg">
                <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${dot[i.tone]}`} />
                <b className="font-display text-base text-portal-ink">{i.count}{i.more ? '+' : ''}</b>
                <span className="flex-1">{i.label}</span>
                <span aria-hidden className="text-portal-muted">›</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
