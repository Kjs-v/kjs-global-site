'use client';
// Tabs at the top of a group of pages: Leads (Leads · All Enquiries · Koko · Internal), Employees (People · Team ·
// Monitoring), Attendance (Mine · Team). Each tab is its own page, shown only to people who may open it (and whose
// area is on), with its own count (new leads from the portal's 30-second check; Monitoring's unlock requests and
// alerts). One tab left: no bar. `compact`: a small switch for the attendance workspace's top bar.
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useMonitorCount } from '@/features/monitoring/monitoring';
import { useMe } from '@/shared/lib/me';
import { useUpdates } from '@/shared/lib/updates';
import { tabsFor, type Tab } from './nav';

export default function PageTabs({ tabs, label, compact = false }: { tabs: Tab[]; label: string; compact?: boolean }) {
  const me = useMe();
  const u = useUpdates(me.id);
  const monitoring = useMonitorCount();
  const path = usePathname().replace(/^\/[^/]+(?=\/(admin|employee)(\/|$))/, ''); // a locale prefix
  const mine = tabsFor(tabs, me);
  if (mine.length < 2) return null;
  const count = (t: Tab): number => {
    if (t.badge === 'monitoring') return monitoring ?? 0;
    if (!t.badge || !u?.leads) return 0;
    return t.badge === 'leads' ? u.leads.all : t.badge === 'koko' || t.badge === 'internal' ? u.leads[t.badge] : 0;
  };
  return (
    <nav aria-label={label} className={compact ? 'flex gap-0.5 rounded border border-slate-300 p-0.5 text-xs print:hidden' : 'flex flex-wrap gap-1 border-b print:hidden newlook:flex-nowrap newlook:gap-5 newlook:overflow-x-auto newlook:border-b-0 newlook:shadow-[inset_0_-1px_0_rgb(var(--portal-line))] newlook:[scrollbar-width:none] newlook:[&::-webkit-scrollbar]:hidden'}>
      {mine.map((t) => {
        const here = path === t.href || path.startsWith(t.href + '/');
        const n = count(t);
        return (
          <Link key={t.href} href={t.href} aria-current={here ? 'page' : undefined}
            className={compact
              ? `flex items-center gap-1 rounded px-2.5 py-1 font-semibold ${here ? 'bg-ink text-white' : 'text-slate-600 hover:bg-slate-100'}`
              // New look: one row that scrolls sideways on a phone (tabs never squeeze), gold line under the open tab.
              // The grey line is a shadow, not a border: the scrolling row would cut the open tab's line in half.
              : `-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm font-semibold newlook:mb-0 newlook:flex-none newlook:whitespace-nowrap newlook:focus-visible:outline-offset-[-2px] newlook:px-1 newlook:py-2.5 ${here ? 'border-forest text-forest newlook:border-portal-gold newlook:text-portal-ink' : 'border-transparent text-slate-600 hover:text-slate-900 newlook:text-portal-muted newlook:hover:text-portal-ink'}`}>
            {t.label}
            {n > 0 && (
              <span className="rounded-full bg-red-600 px-1.5 text-xs font-bold text-white">
                {n > 99 ? '99+' : n}<span className="sr-only">{t.badge === 'monitoring' ? ' waiting' : ' new'}</span>
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
