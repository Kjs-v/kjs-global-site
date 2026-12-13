'use client';
// The leads page (plan E): every enquiry and imported record in one list. Filter, tick or pick a range, give to one
// or more people (a number each, or split evenly), one ticket each. Rows already with someone are never moved.
// Reading changes nothing; giving changes only who holds a row.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, ApiFailure } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { fmtDay, Msg, Pill } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { useOutcomes } from '@/features/leads/outcomes';
import type { Category } from '@/features/catalogue/api';
import {
  type AssignResult, type HubFilters, type HubPage, type HubPerson, type HubRow, hubParams, NO_FILTERS, shares,
} from './api';

const STATES: [string, string][] = [['', 'All'], ['unassigned', 'Unassigned'], ['assigned', 'With someone'], ['closed', 'Closed']];
type Mode = 'latest' | 'oldest' | 'picked';

export default function LeadsHub() {
  const me = useMe();
  const outcomes = useOutcomes();
  const [f, setF] = useState<HubFilters>(NO_FILTERS);
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<HubPage | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [cats, setCats] = useState<Category[]>([]);
  const [countries, setCountries] = useState<string[]>([]);
  const [people, setPeople] = useState<HubPerson[]>([]);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const asked = useRef(0); // only the newest request may fill the table (a slow older search must not)
  const load = useCallback(() => {
    setErr(null);
    const n = ++asked.current;
    api<HubPage>(`/admin/leads-hub?${hubParams(f, { offset: String(offset) })}`)
      // A new page: ticks are only ever for rows on screen (a tick made on the old rows before it arrived goes)
      .then((p) => { if (n === asked.current) { setPage(p); setPicked(new Set()); } })
      .catch((e) => { if (n === asked.current) setErr(e); });
  }, [f, offset]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    api<Category[]>('/public/categories').then(setCats).catch(() => setCats([]));
    api<string[]>('/admin/leads-hub/countries').then(setCountries).catch(() => setCountries([]));
    api<HubPerson[]>('/admin/leads-hub/people').then(setPeople).catch(() => setPeople([]));
  }, []);

  // New filters: back to page 1, and ticks go (never give rows that are no longer on screen)
  const set = (k: keyof HubFilters, v: string) => { setF({ ...f, [k]: v } as HubFilters); setOffset(0); setPicked(new Set()); };
  const label = (k: string) => outcomes.find((o) => o.key === k)?.label ?? k.replace(/_/g, ' ');

  if (err) return <LoadError error={err} onRetry={load} />;
  if (!page) return <Loading />;
  const size = page.rows.length;
  const shown = page.rows;
  const allTicked = shown.length > 0 && shown.every((r) => picked.has(r.key));

  function tick(key: string, on: boolean) {
    const next = new Set(picked);
    if (on) next.add(key); else next.delete(key);
    setPicked(next);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {STATES.map(([k, l]) => (
          <button key={k} onClick={() => set('state', k)} className={`rounded-full px-3 py-1 text-sm font-semibold ${f.state === k ? 'bg-ink text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{l}</button>
        ))}
        {me.permissions.includes('leads.download') && <Download f={f} total={page.total} />}
      </div>
      <Msg msg={msg} keep />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="card overflow-hidden">
          <div className="flex flex-wrap gap-2 border-b p-3 text-sm">
            <select value={f.kind} onChange={(e) => set('kind', e.target.value)} className="input w-auto" aria-label="Kind">
              <option value="">Enquiries and records</option><option value="lead">Enquiries only</option><option value="record">Imported records only</option>
            </select>
            <select value={f.result} onChange={(e) => set('result', e.target.value)} className="input w-auto" aria-label="Result">
              <option value="*">Any result</option><option value="">No result yet</option>
              {outcomes.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
            </select>
            <select value={f.category} onChange={(e) => set('category', e.target.value)} className="input w-auto" aria-label="Category">
              <option value="">Any category</option>{cats.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
            </select>
            <select value={f.country} onChange={(e) => set('country', e.target.value)} className="input w-auto" aria-label="Country">
              <option value="">Any country</option>{countries.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <select value={f.person} onChange={(e) => set('person', e.target.value)} className="input w-auto" aria-label="With">
              <option value="">Anyone</option>{people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
            <select value={f.order} onChange={(e) => set('order', e.target.value)} className="input w-auto" aria-label="Order">
              <option value="new">Newest first</option><option value="old">Oldest first</option>
            </select>
            <input type="date" value={f.date_from} onChange={(e) => set('date_from', e.target.value)} className="input w-auto" aria-label="Added from" />
            <input type="date" value={f.date_to} onChange={(e) => set('date_to', e.target.value)} className="input w-auto" aria-label="Added to" />
            <input type="search" value={f.q} onChange={(e) => set('q', e.target.value)} placeholder="Search name, company, email, phone" maxLength={100} className="input min-w-[12rem] flex-1" />
            {JSON.stringify(f) !== JSON.stringify(NO_FILTERS) && <button onClick={() => { setF(NO_FILTERS); setOffset(0); setPicked(new Set()); }} className="btn-ghost">Clear</button>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                <tr>
                  <th className="p-2"><input type="checkbox" checked={allTicked} onChange={(e) => { const n = new Set(picked); shown.forEach((r) => (e.target.checked ? n.add(r.key) : n.delete(r.key))); setPicked(n); }} aria-label="Tick this page" /></th>
                  <th className="p-2">Name / company</th><th className="p-2">Kind</th><th className="p-2">Category</th><th className="p-2">Country</th>
                  <th className="p-2">State</th><th className="p-2">Result</th><th className="p-2">With</th><th className="p-2">Added</th>
                </tr>
              </thead>
              <tbody>
                {shown.length === 0 && <tr><td colSpan={9} className="p-8 text-center text-slate-500">Nothing matches these filters.</td></tr>}
                {shown.map((r) => <Row key={r.key} r={r} ticked={picked.has(r.key)} onTick={tick} label={label} />)}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between gap-3 p-3 text-sm text-slate-500">
            <span>{page.total ? `${offset + 1}–${offset + size} of ${page.total}` : '0'}{picked.size ? ` · ${picked.size} ticked` : ''}</span>
            <span className="flex gap-2">
              <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - Math.max(size, 1)))} className="btn-ghost">‹ Previous</button>
              <button disabled={offset + size >= page.total} onClick={() => setOffset(offset + size)} className="btn-ghost">Next ›</button>
            </span>
          </div>
        </div>
        <AssignPanel
          f={f} people={people} picked={picked}
          onDone={(r) => {
            setPicked(new Set());
            const who = r.given.map((g) => `${g.name} ${g.leads + g.records}`).join(', ');
            const extra = [r.skipped ? `${r.skipped} skipped (already with someone or worked)` : '', r.not_given ? `${r.not_given} left over (numbers ran out)` : ''].filter(Boolean).join('; ');
            setMsg({ ok: r.given.length > 0, text: r.given.length ? `Given: ${who}. One ticket each.${extra ? ` ${extra}.` : ''}` : `Nothing given.${extra ? ` ${extra}.` : ''}` });
            if (offset) setOffset(0); else load(); // fewer rows now: page 1, never an empty later page
          }}
          onError={(t) => setMsg({ ok: false, text: t })}
        />
      </div>
    </div>
  );
}

function Row({ r, ticked, onTick, label }: { r: HubRow; ticked: boolean; onTick: (k: string, on: boolean) => void; label: (k: string) => string }) {
  const state = r.status === 'closed' || r.status === 'done' || r.status === 'skipped' ? 'closed' : r.person ? 'with someone' : 'unassigned';
  return (
    <tr className="border-t">
      <td className="p-2"><input type="checkbox" checked={ticked} onChange={(e) => onTick(r.key, e.target.checked)} aria-label={`Tick ${r.name}`} /></td>
      <td className="p-2"><span className="font-semibold">{r.name}</span>{r.company && r.company !== r.name && <span className="block text-xs text-slate-500">{r.company}</span>}</td>
      <td className="p-2 text-xs text-slate-500">{r.kind === 'lead' ? 'Enquiry' : 'Record'}</td>
      <td className="p-2">{r.category || '—'}</td>
      <td className="p-2">{r.country || '—'}</td>
      <td className="p-2"><Pill value={state === 'closed' ? 'off' : state === 'unassigned' ? 'ok' : 'todo'} label={state} /></td>
      <td className="p-2">{r.result ? label(r.result) : '—'}</td>
      <td className="p-2">{r.person ?? '—'}</td>
      <td className="p-2 whitespace-nowrap">{fmtDay(r.created_at.slice(0, 10))}</td>
    </tr>
  );
}

function AssignPanel({ f, people, picked, onDone, onError }: {
  f: HubFilters; people: HubPerson[]; picked: Set<string>; onDone: (r: AssignResult) => void; onError: (t: string) => void;
}) {
  const [mode, setMode] = useState<Mode>('latest');
  const [n, setN] = useState(50);
  const [chosen, setChosen] = useState<Record<number, string>>({}); // person id -> typed number ('' = even)
  const [busy, setBusy] = useState(false);
  const ids = Object.keys(chosen).map(Number);
  const counts = ids.map((i) => (chosen[i] === '' ? null : Math.min(100000, Math.max(0, Math.floor(Number(chosen[i]) || 0)))));
  const want = mode === 'picked' ? picked.size : n;
  const plan = useMemo(() => shares(want, counts), [want, counts]);

  // Someone who can't open My batches takes enquiries only: records are left out (else the whole give is refused)
  const leadsOnly = ids.some((id) => people.find((p) => p.id === id)?.records === false);

  /** The keys to send: ticked rows, or the first N unassigned rows of the current filters (newest or oldest). */
  async function keys(): Promise<string[]> {
    // A buyer's row is person:<id> (all their enquiries); lead:<id> from an old tab
    if (mode === 'picked') return [...picked].filter((k) => !leadsOnly || k.startsWith('person:') || k.startsWith('lead:'));
    const out: string[] = [];
    let offset = 0;
    while (out.length < n) {
      const p = await api<HubPage>(`/admin/leads-hub?${hubParams({ ...f, state: 'unassigned', order: mode === 'latest' ? 'new' : 'old', ...(leadsOnly ? { kind: 'lead' } : {}) }, { offset: String(offset) })}`);
      out.push(...p.rows.map((r) => r.key));
      offset += p.rows.length;
      if (!p.rows.length || offset >= p.total) break;
    }
    return out.slice(0, n);
  }

  async function go() {
    if (!ids.length) return onError('Pick at least one person.');
    if (leadsOnly && f.kind === 'record') return onError('Someone picked takes enquiries only, and this list shows imported records only.');
    // One click can hand out hundreds of leads and raise tickets: say what will happen first
    const names = ids.map((id, i) => `${people.find((p) => p.id === id)?.name ?? 'someone'} ${plan[i] ?? 0}`).join(', ');
    if (!confirm(`Give up to ${want} leads (${names})? One ticket each. Rows already with someone are skipped.`)) return;
    setBusy(true);
    try {
      const k = await keys();
      if (!k.length) { onError('Nothing unassigned matches these filters.'); return; }
      const r = await api<AssignResult>('/admin/leads-hub/assign', {
        method: 'POST',
        body: { keys: k, people: ids.map((id, i) => ({ user_id: id, count: counts.every((c) => c === null) ? null : counts[i] ?? 0 })) },
      });
      setChosen({});
      onDone(r);
    } catch (e) {
      onError(e instanceof ApiFailure ? e.message : 'Could not give them out.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="card h-fit space-y-3 p-4 text-sm lg:sticky lg:top-4">
      <h2 className="text-lg font-bold">Give from this list</h2>
      <p className="text-slate-500">Uses the filters on the left. Only unassigned rows with no result are given; anything already with someone is skipped.</p>
      <div>
        <p className="label">Which ones</p>
        <div className="grid grid-cols-3 gap-1">
          {([['latest', 'Latest'], ['oldest', 'Oldest'], ['picked', 'Ticked']] as [Mode, string][]).map(([m, l]) => (
            <button key={m} onClick={() => setMode(m)} className={`rounded-lg px-2 py-1.5 font-semibold ${mode === m ? 'bg-ink text-white' : 'bg-slate-50 ring-1 ring-slate-200'}`}>{l}</button>
          ))}
        </div>
        {mode !== 'picked'
          ? <label className="mt-2 block"><span className="label">How many</span><input type="number" min={1} max={500} value={n} onChange={(e) => setN(Math.max(1, Math.min(500, Number(e.target.value) || 1)))} className="input" /></label>
          : <p className="mt-2 text-slate-500">{picked.size} ticked rows.</p>}
      </div>
      <div>
        <p className="label">To (one or more): leave the numbers empty to split evenly</p>
        <div className="max-h-56 space-y-1 overflow-y-auto rounded-lg bg-slate-50 p-2 ring-1 ring-slate-200">
          {people.map((p) => {
            const on = p.id in chosen;
            const i = ids.indexOf(p.id);
            return (
              <label key={p.id} className={`flex items-center gap-2 ${p.on_leave ? 'opacity-50' : ''}`} title={p.on_leave ? 'On leave today' : undefined}>
                <input type="checkbox" checked={on} disabled={p.on_leave} onChange={(e) => { const c = { ...chosen }; if (e.target.checked) c[p.id] = ''; else delete c[p.id]; setChosen(c); }} />
                <span className="flex-1">{p.name}{!p.records && <span className="text-xs text-slate-400"> (enquiries only)</span>}</span>
                {on && <input type="number" min={0} value={chosen[p.id]} placeholder={String(plan[i] ?? '')} onChange={(e) => setChosen({ ...chosen, [p.id]: e.target.value })} className="input w-16 py-1" aria-label={`How many for ${p.name}`} />}
              </label>
            );
          })}
        </div>
      </div>
      {leadsOnly && <p className="text-xs text-slate-500">Someone picked takes enquiries only: imported records are left out of this give.</p>}
      {ids.length > 0 && <p className="rounded-lg bg-slate-50 p-2">Up to <b>{want}</b>: {ids.map((id, i) => `${people.find((p) => p.id === id)?.name} ${plan[i] ?? 0}`).join(', ')}. One ticket each.</p>}
      <button onClick={go} disabled={busy || !ids.length || (mode === 'picked' && !picked.size)} className="btn-dark w-full">{busy ? 'Giving…' : 'Give and raise tickets'}</button>
    </aside>
  );
}

function Download({ f, total }: { f: HubFilters; total: number }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  async function go() {
    setBusy(true);
    setErr('');
    try {
      const res = await fetch(`/api/v1/admin/leads-hub/export?${hubParams(f)}`, { headers: { 'x-requested-with': 'kjs' } });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.message ?? 'Download failed.');
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = `KJS_leads_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000); // some browsers start the download after the click returns
    } catch (e) {
      setErr(e instanceof Error && e.name === 'Error' ? e.message : 'Download failed. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <span className="ml-auto flex items-center gap-2">
      {err && <span className="text-sm text-red-700">{err}</span>}
      <button onClick={go} disabled={busy || !total} className="btn-ghost">{busy ? 'Preparing…' : `Download ${total} as Excel`}</button>
    </span>
  );
}
