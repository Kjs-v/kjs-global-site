'use client';
// Tasks & Track on a phone (below md): one card per ticket in place of the table, which doesn't fit there. The
// same facts as a table row: number and tags, status, the title (two lines), severity and project, both SLAs and
// the assignee. The title is the card's button; it stretches over the whole card, so a tap anywhere opens it.
import { Chip } from '@/shared/ui/ui';
import SlaText from './SlaText';
import StatusChip from './StatusChip';
import { isDone, ticketSla, type Ticket, type TicketSettings } from './tickets';

export default function TicketCards({ items, settings, w, onOpen, empty }: {
  items: Ticket[]; settings: TicketSettings; w: (x: string) => string; onOpen: (id: number) => void; empty: React.ReactNode;
}) {
  if (!items.length) return <div className="border-t border-slate-100 px-4 py-12 text-center text-slate-500">{empty}</div>;
  return (
    <ul className="divide-y divide-slate-100 border-t border-slate-100">
      {items.map((t) => {
        const done = isDone(settings, t.status);
        const p1 = settings.severities.find((s) => s.key === t.severity)?.p1;
        const sla = ticketSla(t);
        return (
          <li key={t.id} className="relative flex flex-col gap-2 px-4 py-3.5 transition hover:bg-amber-50/60">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className={`font-mono text-[13px] font-semibold ${done ? 'text-slate-400' : 'text-portal-ink'}`}>{t.label}</span>
              {t.escalated && <Chip tone="bad">{w('Escalated')}</Chip>}
              {t.source === 'report' && <Chip tone="info">{w('Reported problem')}</Chip>}
              {t.source === 'board' && <Chip tone="info">{w('Order board')}</Chip>}
              {t.source === 'lead' && <Chip tone="info">{w('Lead')}</Chip>}
              <span className="ml-auto"><StatusChip settings={settings} status={t.status} w={w} /></span>
            </div>
            {/* after:inset-0: the button covers the card, so the whole card opens the ticket */}
            <button type="button" onClick={() => onOpen(t.id)} aria-label={`${t.label}: ${t.title}`}
              className="line-clamp-2 text-left text-[15px] font-semibold leading-snug text-portal-ink after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:rounded-lg focus-visible:after:ring-2 focus-visible:after:ring-portal-gold">
              {t.title}
            </button>
            <div className="text-[13px] text-slate-600">
              <span aria-hidden className={`mr-1.5 inline-block h-2 w-2 rounded-full ${p1 ? 'bg-red-600' : 'bg-slate-400'}`} />
              {w(t.severity)} · {w(t.project)}{t.sub_project ? ` · ${w(t.sub_project)}` : ''}
            </div>
            <div className="grid grid-cols-2 gap-3 border-t border-slate-100 pt-2 text-[13px]">
              <div><div className="text-xs text-slate-500">{w('Response SLA')}</div><SlaText cell={sla.response} /></div>
              <div><div className="text-xs text-slate-500">{w('Resolution SLA')}</div><SlaText cell={sla.resolution} /></div>
            </div>
            <div className="truncate text-[13px]">
              <span className="text-slate-500">{w('Assignee')}: </span>
              {t.assignee
                ? <span className="font-medium text-slate-700">{t.assignee.name}</span>
                : <span className="font-medium text-amber-700">{w('No one yet')}</span>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
