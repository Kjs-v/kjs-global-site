'use client';
// The tabs at the top of the lead pages (Leads · All Enquiries · Koko · Internal): each is its own page, shown only to
// people who may open it, with its own count of new leads (the portal's 30-second check). One tab left: no bar.
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useMe } from '@/shared/lib/me';
import { useUpdates } from '@/shared/lib/updates';
import { LEAD_TABS, tabsFor, type Tab } from './nav';

export default function LeadTabs() {
  const me = useMe();
  const u = useUpdates(me.id);
  const path = usePathname().replace(/^\/[^/]+(?=\/(admin|employee)(\/|$))/, ''); // a locale prefix
  const tabs = tabsFor(LEAD_TABS, me);
  if (tabs.length < 2) return null;
  const count = (t: Tab): number => {
    if (!t.badge || !u?.leads) return 0;
    return t.badge === 'leads' ? u.leads.all : t.badge === 'koko' || t.badge === 'internal' ? u.leads[t.badge] : 0;
  };
  return (
    <nav aria-label="Lead lists" className="flex flex-wrap gap-1 border-b print:hidden">
      {tabs.map((t) => {
        const here = path === t.href || path.startsWith(t.href + '/');
        const n = count(t);
        return (
          <Link key={t.href} href={t.href} aria-current={here ? 'page' : undefined}
            className={`-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-semibold ${here ? 'border-forest text-forest' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>
            {t.label}
            {n > 0 && (
              <span className="rounded-full bg-red-600 px-1.5 text-xs font-bold text-white">
                {n > 99 ? '99+' : n}<span className="sr-only"> new</span>
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
