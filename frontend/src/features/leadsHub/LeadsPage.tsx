'use client';
// The one Leads page (decided by Vineet, 13 Dec 2026): every buyer and imported record in one list. Website / Koko /
// Internal are chips, the rest is one filter bar; the filters live in the address. Ticking rows shows a bar to give
// them out (one ticket each), "Give in bulk" gives the latest / oldest N. + Add lead and Import open in a drawer.
// Staff (leads.view only) see their own + unassigned buyers and no give, download or records.
import { useCallback, useEffect, useRef, useState } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { api } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import { useOnUpdate, useUpdates } from '@/shared/lib/updates';
import { Msg } from '@/shared/ui/ui';
import Drawer from '@/shared/ui/Drawer';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { useOutcomes } from '@/features/leads/outcomes';
import AddLead from '@/features/leads/AddLead';
import ImportLeads from '@/features/leads/ImportLeads';
import type { Category } from '@/features/catalogue/api';
import AgentStatus from '@/features/leadAgent/AgentStatus';
import FilterBar from './FilterBar';
import LeadsList from './LeadsList';
import GiveDrawer from './GiveDrawer';
import {
  type AssignResult, type HubFilters, type HubPage, type HubPerson, filtersFrom, filtersQuery, hubParams, NO_FILTERS, SOURCES,
} from './api';

type Panel = null | 'add' | 'import' | 'give' | 'give-ticked';

export default function LeadsPage() {
  const me = useMe();
  const perms = me.permissions;
  const canGive = perms.includes('leads.assign');
  const canDownload = canGive && perms.includes('leads.download');
  const staff = !canGive && !perms.includes('leads.view_all');
  const works = perms.includes('leads.view'); // adds leads and opens them (the lead endpoints need leads.view)
  const seesAll = perms.includes('leads.view_all');
  // "Lead agent" chip: records sent by the lead platform. Only for people who see records in this list (not staff)
  const agent = !staff && canSee(me, 'batches') && canSee(me, 'lead_agent');
  const sources = SOURCES.filter(([k]) => k !== 'lead_agent' || agent);
  const outcomes = useOutcomes();
  const updates = useUpdates(me.id);
  const router = useRouter();
  const path = usePathname();
  const qs = useSearchParams().toString(); // the filters, as the address has them
  const f = filtersFrom(new URLSearchParams(qs));
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<HubPage | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [cats, setCats] = useState<Category[]>([]);
  const [countries, setCountries] = useState<string[]>([]);
  const [people, setPeople] = useState<HubPerson[]>([]);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [panel, setPanel] = useState<Panel>(null);
  const [atQs, setAtQs] = useState(qs);
  if (qs !== atQs) { setAtQs(qs); setOffset(0); setPicked(new Set()); } // the filters changed (menu link, Back): page 1

  const asked = useRef(0); // only the newest request may fill the list (a slow older search must not)
  const [reloads, setReloads] = useState(0);
  const load = useCallback(() => setReloads((n) => n + 1), []); // "Try again", a lead changed, rows given
  useEffect(() => {
    const n = ++asked.current;
    api<HubPage>(`/admin/leads-hub?${hubParams(filtersFrom(new URLSearchParams(qs)), { offset: String(offset) })}`)
      // Ticks are only ever for rows on screen: a reload (a lead changed, rows given) keeps the ones still there
      .then((p) => {
        if (n !== asked.current) return;
        setErr(null);
        setPage(p);
        const here = new Set(p.rows.map((r) => r.key));
        setPicked((old) => new Set([...old].filter((k) => here.has(k))));
      })
      .catch((e) => { if (n === asked.current) setErr(e); });
  }, [qs, offset, reloads]);
  useOnUpdate(me.id, (u) => u.leads?.changed, load); // a lead changed or arrived: reload
  useEffect(() => {
    api<Category[]>('/public/categories').then(setCats).catch(() => setCats([]));
    api<string[]>('/admin/leads-hub/countries').then(setCountries).catch(() => setCountries([]));
    if (canGive) api<HubPerson[]>('/admin/leads-hub/people').then(setPeople).catch(() => setPeople([]));
  }, [canGive]);

  // A filter change goes into the address (replace: Back leaves the page, not each keystroke); page 1, ticks go
  const go = (next: HubFilters) => {
    setOffset(0);
    setPicked(new Set());
    router.replace(`${path}${filtersQuery(next)}`, { scroll: false });
  };
  const set = (k: keyof HubFilters, v: string) => go({ ...f, [k]: v } as HubFilters);
  const setMany = (v: Partial<HubFilters>) => go({ ...f, ...v });
  const label = (k: string) => outcomes.find((o) => o.key === k)?.label ?? k.replace(/_/g, ' ');
  const tick = (keys: string[], on: boolean) => {
    const next = new Set(picked);
    for (const k of keys) if (on) next.add(k); else next.delete(k);
    setPicked(next);
  };
  const given = (r: AssignResult) => {
    setPanel(null);
    setPicked(new Set());
    const who = r.given.map((g) => `${g.name} ${g.leads + g.records}`).join(', ');
    const extra = [r.skipped ? `${r.skipped} skipped (already with someone or worked)` : '', r.not_given ? `${r.not_given} left over (numbers ran out)` : ''].filter(Boolean).join('; ');
    setMsg({ ok: r.given.length > 0, text: r.given.length ? `Given: ${who}. One ticket each.${extra ? ` ${extra}.` : ''}` : `Nothing given.${extra ? ` ${extra}.` : ''}` });
    if (offset) setOffset(0); else load(); // fewer rows now: page 1, never an empty later page
  };
  // New leads per chip (the portal's 30-second check): website = all minus Koko minus internal
  const newOf = (s: string) => {
    const l = updates?.leads;
    if (!l) return 0;
    if (s === 'lead_agent') return 0; // records, not enquiries: the new-enquiry counts don't cover them
    return s === '' ? l.all : s === 'koko' ? l.koko : s === 'internal' ? l.internal : Math.max(0, l.all - l.koko - l.internal);
  };

  const size = page?.rows.length ?? 0;
  return (
    <div className="space-y-5 pb-24">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">Leads</h1>
          <p className="mt-1 text-sm text-slate-600 sm:text-base">
            {staff ? 'Your leads and the unassigned ones.' : 'Every enquiry and record in one list.'}
            {page && <> <b className="text-slate-900">{page.total}</b> {page.total === 1 ? 'row' : 'rows'}</>}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canDownload && <Download f={f} total={page?.total ?? 0} />}
          {works && <button type="button" onClick={() => setPanel('import')} className="btn-ghost h-10">Import</button>}
          {works && <button type="button" onClick={() => setPanel('add')} className="btn-dark h-10">+ Add lead</button>}
        </div>
      </div>

      <div className="flex gap-2 overflow-x-auto [scrollbar-width:none]" role="group" aria-label="Source">
        {sources.map(([k, l]) => {
          const on = f.source === k;
          const n = newOf(k);
          return (
            <button key={k} type="button" onClick={() => set('source', k)} aria-pressed={on}
              className={`flex h-10 flex-none items-center gap-2 rounded-full px-4 text-sm font-semibold ${on ? 'bg-ink text-white' : 'bg-white text-slate-700 ring-1 ring-slate-300'}`}>
              {l}
              {n > 0 && <span className={`rounded-full px-1.5 text-xs font-bold ${on ? 'bg-amber-400 text-slate-900' : 'bg-red-600 text-white'}`}>{n > 99 ? '99+' : n}<span className="sr-only"> new</span></span>}
            </button>
          );
        })}
      </div>

      {f.source === 'lead_agent' && perms.includes('records.lead_agent') && <AgentStatus />}

      <Msg msg={msg} keep />

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <div className="flex flex-wrap items-start gap-2">
          <div className="min-w-0 flex-1">
            <FilterBar f={f} set={set} setMany={setMany} clear={() => go({ ...NO_FILTERS, source: f.source })} cats={cats}
              countries={countries} people={people} outcomes={outcomes} staff={staff} records={!staff} meId={me.id} />
          </div>
          {canGive && (
            <button type="button" onClick={() => setPanel('give')} className="m-3 h-10 rounded-lg px-4 text-sm font-semibold ring-1 ring-ink sm:m-4">Give in bulk</button>
          )}
        </div>
        <div className="border-t">
          {err ? <div className="p-4"><LoadError error={err} onRetry={load} /></div>
            : !page ? <Loading />
              : <LeadsList rows={page.rows} picked={picked} onTick={tick} canTick={canGive} label={label}
                  canOpen={(r) => works && (seesAll || r.person_id === null || r.person_id === me.id)} />}
        </div>
        {page && page.total > 0 && (
          <div className="flex items-center justify-between gap-3 border-t p-3 text-sm text-slate-600">
            <span>{`${offset + 1}–${offset + size} of ${page.total}`}</span>
            <span className="flex gap-2">
              <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - Math.max(size, 1)))} className="btn-ghost">‹ Previous</button>
              <button type="button" disabled={offset + size >= page.total} onClick={() => setOffset(offset + size)} className="btn-ghost">Next ›</button>
            </span>
          </div>
        )}
      </div>

      {canGive && picked.size > 0 && panel === null && (
        <div className="fixed inset-x-3 bottom-4 z-40 mx-auto flex max-w-xl items-center gap-3 rounded-xl bg-ink py-2.5 pl-5 pr-2.5 text-white shadow-xl print:hidden">
          <span className="font-semibold">{picked.size} ticked</span>
          <span className="hidden text-sm text-slate-300 sm:inline">One ticket per person</span>
          <button type="button" onClick={() => setPicked(new Set())} className="ml-auto h-10 px-3 text-sm text-slate-200">Untick</button>
          <button type="button" onClick={() => setPanel('give-ticked')} className="h-10 rounded-lg bg-amber-400 px-4 font-bold text-slate-900">Give…</button>
        </div>
      )}

      {(panel === 'give' || panel === 'give-ticked') && (
        <Drawer title="Give leads" onClose={() => setPanel(null)}>
          <GiveDrawer f={f} people={people} picked={picked} start={panel === 'give-ticked' ? 'picked' : 'latest'}
            onDone={given} onError={() => undefined} />
        </Drawer>
      )}
      {panel === 'add' && (
        <Drawer title="Add a lead" onClose={() => setPanel(null)} wide ask="Close the form? What you typed is not saved.">
          <AddLead onSaved={load} />
        </Drawer>
      )}
      {panel === 'import' && (
        <Drawer title="Import leads from Excel / CSV" onClose={() => setPanel(null)} wide ask="Close? A file you picked is not imported yet.">
          <ImportLeads onDone={load} />
        </Drawer>
      )}
    </div>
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
    <span className="flex items-center gap-2">
      {err && <span role="alert" className="text-sm text-red-700">{err}</span>}
      <button type="button" onClick={go} disabled={busy || !total} className="btn-ghost h-10">{busy ? 'Preparing…' : 'Download'}</button>
    </span>
  );
}
