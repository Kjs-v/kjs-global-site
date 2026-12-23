'use client';
// The Leads page's rows: one per buyer (all their enquiries) or imported record. A table on a computer, cards on a
// phone. A name opens the buyer's newest enquiry. Tick boxes only for someone who may give leads out.
import Link from 'next/link';
import { fmtDay } from '@/shared/ui/ui';
import type { HubRow } from './api';

type State = 'unassigned' | 'with someone' | 'closed';
const stateOf = (r: HubRow): State =>
  r.status === 'closed' || r.status === 'done' || r.status === 'skipped' ? 'closed' : r.person ? 'with someone' : 'unassigned';
const STATE_LOOK: Record<State, string> = {
  unassigned: 'bg-emerald-100 text-emerald-800',
  'with someone': 'bg-indigo-100 text-indigo-800',
  closed: 'bg-slate-100 text-slate-700',
};
// Where the buyer came from: a word plus a colour (never colour alone)
const SOURCE: Record<string, [string, string]> = {
  koko: ['Koko', 'text-purple-700'],
  internal: ['Internal', 'text-amber-800'],
  record: ['Record', 'text-slate-600'],
  lead_agent: ['Lead agent', 'text-emerald-800'], // a record the KJS lead platform sent
};
const sourceOf = (r: HubRow): [string, string] =>
  r.kind === 'record' ? (r.source === 'lead_agent' ? SOURCE.lead_agent : SOURCE.record) : SOURCE[r.source] ?? ['Website', 'text-sky-800'];

export default function LeadsList({ rows, picked, onTick, canTick, label, canOpen }: {
  rows: HubRow[]; picked: Set<string>; onTick: (keys: string[], on: boolean) => void; canTick: boolean;
  label: (k: string) => string; // an outcome key in words
  canOpen: (r: HubRow) => boolean; // may this person open the lead page (never a link to a refused page)
}) {
  if (rows.length === 0) return <p className="p-10 text-center text-slate-500">Nothing matches these filters.</p>;
  const allTicked = rows.every((r) => picked.has(r.key));
  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold text-slate-600">
            <tr>
              {canTick && (
                <th className="w-10 p-3">
                  <input type="checkbox" checked={allTicked} onChange={(e) => onTick(rows.map((r) => r.key), e.target.checked)} aria-label="Tick this page" />
                </th>
              )}
              <th className="p-3">Name</th><th className="p-3">Category · Country</th><th className="p-3">Status</th>
              <th className="p-3">With</th><th className="p-3">Added</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const [src, srcLook] = sourceOf(r);
              const st = stateOf(r);
              return (
                <tr key={r.key} className="border-t hover:bg-slate-50/60">
                  {canTick && (
                    <td className="p-3"><input type="checkbox" checked={picked.has(r.key)} onChange={(e) => onTick([r.key], e.target.checked)} aria-label={`Tick ${r.name}`} /></td>
                  )}
                  <td className="p-3">
                    <Name r={r} link={canOpen(r)} />
                    <span className="block text-xs text-slate-600">
                      {r.company && r.company !== r.name ? `${r.company} · ` : ''}<span className={`font-semibold ${srcLook}`}>{src}</span>
                      {r.enquiries > 1 && ` · ${r.enquiries} enquiries`}
                    </span>
                  </td>
                  <td className="p-3">{[r.category, r.country].filter(Boolean).join(' · ') || '—'}</td>
                  <td className="p-3">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${STATE_LOOK[st]}`}>{r.result ? label(r.result) : st}</span>
                  </td>
                  <td className="p-3">{r.person ?? '—'}</td>
                  <td className="whitespace-nowrap p-3">{fmtDay(r.created_at.slice(0, 10))}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ul className="space-y-2 p-3 md:hidden">
        {rows.map((r) => {
          const [src, srcLook] = sourceOf(r);
          const st = stateOf(r);
          return (
            <li key={r.key} className={`flex gap-3 rounded-xl border bg-white p-3 ${picked.has(r.key) ? 'border-ink ring-1 ring-ink' : 'border-slate-200'}`}>
              {canTick && <input type="checkbox" checked={picked.has(r.key)} onChange={(e) => onTick([r.key], e.target.checked)} aria-label={`Tick ${r.name}`} className="mt-1 h-5 w-5" />}
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex justify-between gap-2"><Name r={r} link={canOpen(r)} /><span className="shrink-0 text-xs text-slate-600">{fmtDay(r.created_at.slice(0, 10))}</span></div>
                <p className="truncate text-sm text-slate-600">{[r.company !== r.name && r.company, r.category, r.country].filter(Boolean).join(' · ')}{r.enquiries > 1 && ` · ${r.enquiries} enquiries`}</p>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className={`rounded-full px-2.5 py-0.5 font-semibold ${STATE_LOOK[st]}`}>{r.result ? label(r.result) : st}</span>
                  <span className={`font-semibold ${srcLook}`}>{src}</span>
                  {r.person && <span className="text-slate-600">with {r.person}</span>}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </>
  );
}

/** A buyer's name opens their newest enquiry; an imported record has no lead page (it is worked in My batches). */
function Name({ r, link }: { r: HubRow; link: boolean }) {
  return r.kind === 'lead' && link
    ? <Link href={`/employee/contacts/${r.id}`} className="font-semibold text-sky-800 hover:underline">{r.name}</Link>
    : <span className="font-semibold">{r.name}</span>;
}
