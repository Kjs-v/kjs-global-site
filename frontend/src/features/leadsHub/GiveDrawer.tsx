'use client';
// Give leads (the Leads page's drawer): the ticked rows, or the latest / oldest N unassigned of the current filters,
// to one or more people (a number each, or split evenly); one ticket each. A buyer's row gives all their open
// enquiries to one person. Rows already with someone are skipped by the server. The same call as before.
import { useMemo, useState } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { type AssignResult, type HubFilters, type HubPage, type HubPerson, hubParams, shares } from './api';

type Mode = 'latest' | 'oldest' | 'picked';

export default function GiveDrawer({ f, people, picked, start, onDone, onError }: {
  f: HubFilters; people: HubPerson[]; picked: Set<string>; start: Mode;
  onDone: (r: AssignResult) => void; onError: (t: string) => void;
}) {
  const [mode, setMode] = useState<Mode>(start);
  const [n, setN] = useState(50);
  const [chosen, setChosen] = useState<Record<number, string>>({}); // person id -> typed number ('' = even)
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const ids = Object.keys(chosen).map(Number);
  const counts = ids.map((i) => (chosen[i] === '' ? null : Math.min(100000, Math.max(0, Math.floor(Number(chosen[i]) || 0)))));
  const want = mode === 'picked' ? picked.size : n;
  const plan = useMemo(() => shares(want, counts), [want, counts]);
  // Someone who can't open My batches takes enquiries only: records are left out (else the whole give is refused)
  const leadsOnly = ids.some((id) => people.find((p) => p.id === id)?.records === false);
  const fail = (t: string) => { setErr(t); onError(t); };

  /** The keys to send: ticked rows, or the first N unassigned rows of the current filters (newest or oldest). */
  async function keys(): Promise<string[]> {
    if (mode === 'picked') return [...picked].filter((k) => !leadsOnly || k.startsWith('person:') || k.startsWith('lead:'));
    const out: string[] = [];
    let offset = 0;
    while (out.length < n) {
      const q = hubParams({ ...f, state: 'unassigned', order: mode === 'latest' ? 'new' : 'old', ...(leadsOnly ? { kind: 'lead' } : {}) }, { offset: String(offset) });
      const p = await api<HubPage>(`/admin/leads-hub?${q}`);
      out.push(...p.rows.map((r) => r.key));
      offset += p.rows.length;
      if (!p.rows.length || offset >= p.total) break;
    }
    return out.slice(0, n);
  }

  async function go() {
    setErr('');
    if (!ids.length) return fail('Pick at least one person.');
    if (leadsOnly && f.kind === 'record') return fail('Someone picked takes enquiries only, and this list shows imported records only.');
    // One click can hand out hundreds of leads and raise tickets: say what will happen first
    const names = ids.map((id, i) => `${people.find((p) => p.id === id)?.name ?? 'someone'} ${plan[i] ?? 0}`).join(', ');
    if (!confirm(`Give up to ${want} leads (${names})? One ticket each. Rows already with someone are skipped.`)) return;
    setBusy(true);
    try {
      const k = await keys();
      if (!k.length) { fail('Nothing unassigned matches these filters.'); return; }
      const r = await api<AssignResult>('/admin/leads-hub/assign', {
        method: 'POST',
        body: { keys: k, people: ids.map((id, i) => ({ user_id: id, count: counts.every((c) => c === null) ? null : counts[i] ?? 0 })) },
      });
      setChosen({});
      onDone(r);
    } catch (e) {
      fail(errorText(e, 'Could not give them out.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5 text-sm">
      <p className="text-slate-600">Uses the filters on the page. Only unassigned buyers are given; anything already with someone is skipped.</p>
      <div className="space-y-2">
        <p className="label">Which ones</p>
        <div className="grid grid-cols-3 gap-1.5">
          {([['latest', 'Latest'], ['oldest', 'Oldest'], ['picked', `Ticked (${picked.size})`]] as [Mode, string][]).map(([m, l]) => (
            <button key={m} type="button" onClick={() => setMode(m)} aria-pressed={mode === m}
              className={`h-10 rounded-lg font-semibold ${mode === m ? 'bg-ink text-white' : 'bg-white ring-1 ring-slate-300'}`}>{l}</button>
          ))}
        </div>
        {mode !== 'picked' && (
          <label className="block"><span className="label">How many</span>
            <input type="number" min={1} max={500} value={n} onChange={(e) => setN(Math.max(1, Math.min(500, Number(e.target.value) || 1)))} className="input" />
          </label>
        )}
      </div>
      <div className="space-y-2">
        <p className="label">To (one or more): leave the numbers empty to split evenly</p>
        <div className="max-h-72 space-y-1 overflow-y-auto rounded-lg p-2 ring-1 ring-slate-200">
          {people.map((p) => {
            const on = p.id in chosen;
            const i = ids.indexOf(p.id);
            return (
              <label key={p.id} className={`flex min-h-10 items-center gap-2 ${p.on_leave ? 'opacity-60' : ''}`} title={p.on_leave ? 'On leave today' : undefined}>
                <input type="checkbox" checked={on} disabled={p.on_leave} onChange={(e) => { const c = { ...chosen }; if (e.target.checked) c[p.id] = ''; else delete c[p.id]; setChosen(c); }} />
                <span className="flex-1">{p.name}{p.on_leave ? ' (on leave)' : !p.records && <span className="text-xs text-slate-500"> (enquiries only)</span>}</span>
                {on && <input type="number" min={0} value={chosen[p.id]} placeholder={String(plan[i] ?? '')} onChange={(e) => setChosen({ ...chosen, [p.id]: e.target.value })} className="input w-16 py-1" aria-label={`How many for ${p.name}`} />}
              </label>
            );
          })}
        </div>
      </div>
      {leadsOnly && <p className="text-xs text-slate-600">Someone picked takes enquiries only: imported records are left out of this give.</p>}
      {ids.length > 0 && <p className="rounded-lg bg-slate-50 p-3">Up to <b>{want}</b>: {ids.map((id, i) => `${people.find((p) => p.id === id)?.name} ${plan[i] ?? 0}`).join(', ')}. One ticket each.</p>}
      {err && <p role="alert" className="text-red-700">{err}</p>}
      <button type="button" onClick={go} disabled={busy || !ids.length || (mode === 'picked' && !picked.size)} className="btn-dark h-11 w-full">
        {busy ? 'Giving…' : 'Give and raise tickets'}
      </button>
    </div>
  );
}
