'use client';
import { fmtIST } from '@/shared/ui/ui';
import { type Lead, type LeadNote } from '../api';
import { SOURCE } from './source';

export default function Timeline({ lead, notes }: { lead: Lead; notes: LeadNote[] | null }) {
  const events = [
    { at: lead.created_at, title: `Lead received · ${SOURCE[lead.source] ?? lead.source}`, text: lead.created_by_name ? `Added by ${lead.created_by_name}` : '' },
    ...(lead.responded_at ? [{ at: lead.responded_at, title: 'First reply', text: '' }] : []),
    ...(lead.resolved_at ? [{ at: lead.resolved_at, title: 'Closed', text: lead.outcome.replace(/_/g, ' ') }] : []),
    ...(notes ?? []).map((n) => ({ at: n.created_at, title: `${n.kind === 'handover' ? 'Lead shared' : n.kind} · ${n.user_name}`, text: n.text })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <ol className="relative space-y-4 border-l border-slate-200 pl-5">
      {events.map((e, i) => (
        <li key={i} className="relative">
          <span className="absolute -left-[26px] top-1 h-3 w-3 rounded-full border-2 border-white bg-orange-500" />
          <p className="text-sm font-medium capitalize">{e.title}</p>
          <p className="text-xs text-slate-400">{fmtIST(e.at)}</p>
          {e.text && <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{e.text}</p>}
        </li>
      ))}
    </ol>
  );
}
