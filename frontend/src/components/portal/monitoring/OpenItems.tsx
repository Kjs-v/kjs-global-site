'use client';
// Employee Monitoring > One employee > Open apps and tabs: everything that was open, also what was not used. Admins only,
// loaded on demand because every look is written to the activity log. Open is not used: only "Used" is activity.
import { useMemo, useState } from 'react';
import LoadError from '@/components/ui/LoadError';
import { api } from '@/lib/api';
import { minutes } from '@/lib/monitoring';
import { groupItems, type OpenGroup, type OpenItem } from '@/lib/open-items';
import { shotsGone, type PersonDay, type TimelineItem } from '@/lib/person';
import { todayIST } from '@/components/portal/ui';
import { NUM, TH } from './shared';

type Answer = { items: OpenItem[]; cut: boolean; kept_days: number };
// what was asked, and the timeline of that moment: "Used" must not grow while "Open" stays
type Loaded = Answer & { timeline: TimelineItem[] | null; filtered: boolean };
const KINDS: [string, string][] = [['', 'Everything'], ['tab', 'Websites'], ['window', 'Apps'], ['program', 'Background programs']];
const TITLES_SHOWN = 200;
const time = (iso: string) => new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });

export default function OpenItems({ p }: { p: PersonDay }) {
  const [data, setData] = useState<Loaded | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [kind, setKind] = useState('');
  const [q, setQ] = useState('');
  const [system, setSystem] = useState(false);
  const load = () => {
    setBusy(true);
    setErr(null);
    const params = new URLSearchParams({ date: p.day });
    if (kind) params.set('kind', kind);
    if (q.trim()) params.set('q', q.trim());
    if (system) params.set('system', 'true');
    api<Answer>(`/monitoring/people/${p.user.id}/open-items?${params}`)
      .then((d) => setData({ ...d, filtered: !!(q.trim() || kind), timeline: q.trim() || d.cut || p.laptop?.cut ? null : p.timeline })).catch(setErr).finally(() => setBusy(false));
  };
  const groups = useMemo(() => groupItems(data?.items ?? [], data?.timeline ?? null), [data]);
  const nothing = data && (shotsGone(p.day, todayIST(), data.kept_days) && data.kept_days > 0
    ? `Open apps and tabs are kept for ${data.kept_days} days. This day's are no longer kept.` : data.filtered ? 'Nothing matches.' : 'Nothing recorded.');
  return (
    <section className="card overflow-hidden print:hidden">
      <div className="border-b px-4 py-3">
        <h3 className="font-bold">Open apps and tabs</h3>
        <p className="text-sm text-slate-600">Only admins see them. Every look is written to the activity log with your name. Open is not the same as used.</p>
      </div>
      <form className="flex flex-wrap items-center gap-2 p-4" onSubmit={(e) => { e.preventDefault(); load(); }}>
        <select className="input w-auto" aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          {KINDS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
        <input className="input w-auto" aria-label="Search" placeholder="Search, e.g. youtube" maxLength={200} value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={system} onChange={(e) => setSystem(e.target.checked)} /> Windows&apos; own programs too</label>
        <button className="btn-dark" disabled={busy}>{busy ? 'Loading...' : data ? 'Search' : 'Show'}</button>
      </form>
      {err !== null ? <div className="p-3"><LoadError error={err} onRetry={load} /></div>
        : data && (groups.length === 0 ? <p className="px-4 pb-4 text-sm text-slate-600">{nothing}</p> : (
          <div className="overflow-x-auto">
            {data.cut && <p className="px-4 pb-2 text-sm text-amber-800">Too many to show: only the latest are listed. Search, or pick a kind.</p>}
            <table className="w-full min-w-[40rem] text-sm">
              <thead className="text-left text-xs text-slate-600">
                <tr><th className="px-4 py-2 font-semibold">App or site</th><th className={TH}>First</th><th className={TH}>Last</th><th className={`${TH} text-right`}>Open</th><th className={`${TH} text-right`}>Used</th><th className={`${TH} text-right`}>Sound</th></tr>
              </thead>
              <tbody>{groups.map((g) => <Row key={g.key} g={g} />)}</tbody>
            </table>
          </div>
        ))}
    </section>
  );
}

function Row({ g }: { g: OpenGroup }) {
  const [more, setMore] = useState(false);
  const [shown, setShown] = useState(TITLES_SHOWN);
  return (
    <>
      <tr className="border-t">
        <td className="px-4 py-2">
          <button className="text-left font-medium underline-offset-2 hover:underline" aria-expanded={more} onClick={() => setMore(!more)}>{g.name}{g.items.length > 1 && ` (${g.items.length})`}</button>
          {g.kind === 'program' && <span className="ml-2 text-xs text-slate-500">{g.system ? 'Windows' : 'background'}</span>}
        </td>
        <td className="px-2 py-2 tabular-nums">{time(g.first)}</td><td className="px-2 py-2 tabular-nums">{time(g.last)}</td>
        <td className={NUM}>{minutes(Math.round(g.openMin))}</td><td className={`${NUM} font-semibold`}>{g.usedMin === null ? '–' : minutes(Math.round(g.usedMin))}</td>
        <td className={NUM}>{g.soundMin > 0 ? minutes(Math.max(1, Math.round(g.soundMin))) : ''}</td>
      </tr>
      {more && g.items.slice(0, shown).map((i, n) => (
        <tr key={n} className="bg-slate-50 text-slate-700">
          <td className="max-w-md truncate py-1 pl-8 pr-2" title={i.title ?? ''}>{i.title || i.url || '(no title)'}</td>
          <td className="px-2 py-1 tabular-nums">{time(i.started_at)}</td><td className="px-2 py-1 tabular-nums">{time(i.ended_at)}</td>
          <td className={NUM}>{minutes(Math.round((Date.parse(i.ended_at) - Date.parse(i.started_at)) / 60_000))}</td><td /><td />
        </tr>
      ))}
      {more && g.items.length > shown && <tr><td colSpan={6} className="px-8 py-1"><button className="btn-ghost" onClick={() => setShown(shown + TITLES_SHOWN)}>Show more ({g.items.length - shown} left)</button></td></tr>}
    </>
  );
}
