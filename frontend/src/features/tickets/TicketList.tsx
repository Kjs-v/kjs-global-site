'use client';
// Tasks & Track: every ticket, for everyone. Tiles (open, past SLA, waiting for someone, mine), status chips,
// search, filters, a sortable table with pages, New ticket and Take it. All words can be renamed by the super admin
// (word()); the lists (statuses, severities, types, projects) are the super admin's too.
import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { api, type Colleague } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { Button, Chip, fmtIST, PageTitle } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import NewTicket from './NewTicket';
import ReasonDialog from './ReasonDialog';
import TicketPanel from './TicketPanel';
import {
  EMPTY_FILTER, isDone, nextSort, slaState, ticketQuery, toggle, word,
  type Ticket, type TicketFilter, type TicketPage, type TicketSettings,
} from './tickets';

const COLUMNS: [string, string][] = [
  ['number', 'Ticket'], ['title', 'Title'], ['status', 'Status'], ['severity', 'Severity'], ['kind', 'Type'],
  ['project', 'Project'], ['', 'Assignees'], ['created', 'Created'],
];

function ticketId(raw: string | null): number | null {
  const v = Number(raw);
  return raw && Number.isInteger(v) && v > 0 && v < 2 ** 31 ? v : null;
}

export default function TicketList() {
  const me = useMe();
  const [settings, setSettings] = useState<TicketSettings | null>(null);
  const [people, setPeople] = useState<Colleague[]>([]);
  const [data, setData] = useState<TicketPage | null>(null);
  const [f, setF] = useState<TicketFilter>(EMPTY_FILTER);
  const [search, setSearch] = useState('');
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [creating, setCreating] = useState(false);
  const [taking, setTaking] = useState<Ticket | null>(null);
  // ?ticket=12 (links in bells and emails) opens that ticket's panel, also when the link is clicked while this page
  // is already open (the page isn't loaded again then); closing it takes the ?ticket= away
  const urlTicket = ticketId(useSearchParams().get('ticket'));
  const [openId, setOpenIdState] = useState<number | null>(urlTicket);
  useEffect(() => { if (urlTicket !== null) setOpenIdState(urlTicket); }, [urlTicket]);
  const setOpenId = useCallback((v: number | null) => {
    setOpenIdState(v);
    const url = new URL(window.location.href);
    if (v === null) url.searchParams.delete('ticket'); else url.searchParams.set('ticket', String(v));
    window.history.replaceState(window.history.state, '', url);
  }, []);
  const [note, setNote] = useState('');
  const asked = useRef(0);
  const w = (x: string) => word(settings, x);

  const loadSettings = useCallback(() => {
    setLoadErr(null);
    Promise.all([api<TicketSettings>('/tickets/settings'), api<Colleague[]>('/employee/colleagues')])
      .then(([s, p]) => { setSettings(s); setPeople(p); })
      .catch(setLoadErr);
  }, []);
  useEffect(loadSettings, [loadSettings]);

  const load = useCallback(() => {
    const n = ++asked.current; // an older answer arriving late never replaces a newer one
    setLoadErr(null);
    api<TicketPage>(`/tickets?${ticketQuery(f)}`)
      .then((d) => n === asked.current && setData(d))
      .catch((e) => n === asked.current && setLoadErr(e));
  }, [f]);
  useEffect(load, [load]);

  // Search waits until typing stops
  useEffect(() => {
    const t = setTimeout(() => setF((old) => (old.q === search ? old : { ...old, q: search, page: 1 })), 300);
    return () => clearTimeout(t);
  }, [search]);

  const change = (patch: Partial<TicketFilter>) => setF({ ...f, ...patch, page: 1 });
  const one = (k: 'severity' | 'kind' | 'project') => (e: React.ChangeEvent<HTMLSelectElement>) => change({ [k]: e.target.value ? [e.target.value] : [] });
  const filtered = JSON.stringify({ ...f, sort: '', desc: true, size: 0, page: 0 }) !== JSON.stringify({ ...EMPTY_FILTER, sort: '', desc: true, size: 0, page: 0 });

  // Retry here asks for the list again too (it may have failed with the settings)
  if (loadErr && !settings) return <LoadError error={loadErr} onRetry={() => { loadSettings(); load(); }} />;
  if (!settings) return <Loading />;

  const c = data?.counts;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.size)) : 1;
  // The tiles count open tickets only, so clicking one also keeps the list to the open statuses
  const openKeys = settings.statuses.filter((s) => !s.done).map((s) => s.key);
  const onlyOpen = JSON.stringify({ ...f, sort: '', desc: true, page: 1 }) === JSON.stringify({ ...EMPTY_FILTER, sort: '', desc: true, page: 1, size: f.size, status: openKeys });
  const tiles: [string, number | undefined, boolean, () => void][] = [
    ['Open', c?.open, onlyOpen, () => { setSearch(''); setF({ ...EMPTY_FILTER, sort: f.sort, desc: f.desc, status: openKeys }); }],
    ['Past SLA', c?.breached, false, () => {}],
    ['Unassigned', c?.unassigned, f.assignee.length === 1 && f.assignee[0] === 0, () => change({ assignee: [0], status: openKeys })],
    ['Mine', c?.mine, f.assignee.length === 1 && f.assignee[0] === me.id, () => change({ assignee: [me.id], status: openKeys })],
  ];

  return (
    <div className="space-y-5">
      <PageTitle title={w('Tasks & Track')} sub="Every ticket, for everyone. Times in IST.">
        <Button variant="primary" onClick={() => setCreating(true)}>+ {w('New ticket')}</Button>
      </PageTitle>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {tiles.map(([label, n, on, go]) => (
          <button key={label} onClick={go} disabled={label === 'Past SLA'} aria-pressed={on}
            className={`rounded-xl border bg-white p-4 text-left shadow-portal transition ${on ? 'border-portal-gold ring-2 ring-portal-gold/30' : 'border-slate-200 hover:border-slate-300'} disabled:cursor-default`}>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">{w(label)}</div>
            <div className={`mt-1 text-2xl font-bold ${label === 'Past SLA' && n ? 'text-red-700' : 'text-portal-ink'}`}>{n ?? '–'}</div>
          </button>
        ))}
      </div>

      <div className="flex flex-wrap gap-2" role="group" aria-label={w('Status')}>
        {settings.statuses.map((s) => {
          const on = f.status.includes(s.key);
          return (
            <button key={s.key} aria-pressed={on} onClick={() => change({ status: toggle(f.status, s.key) })}
              className={`rounded-full border px-3 py-1 text-xs font-semibold ${on ? 'border-portal-navy bg-portal-navy text-white' : 'border-slate-200 bg-white text-slate-700 hover:border-slate-400'}`}>
              {w(s.key)} <span className={on ? 'text-white/70' : 'text-slate-400'}>{c?.by_status[s.key] ?? 0}</span>
            </button>
          );
        })}
      </div>

      <div className="flex flex-wrap items-end gap-2 text-sm">
        <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} aria-label="Search"
          placeholder={`Search title, ${settings.prefix}number, project or person`} className="input w-72 max-w-full py-1.5" />
        <select aria-label={w('Severity')} value={f.severity[0] ?? ''} onChange={one('severity')} className="input w-auto py-1.5">
          <option value="">{w('Any severity')}</option>{settings.severities.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
        </select>
        <select aria-label={w('Type')} value={f.kind[0] ?? ''} onChange={one('kind')} className="input w-auto py-1.5">
          <option value="">{w('Any type')}</option>{settings.types.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
        </select>
        <select aria-label={w('Project')} value={f.project[0] ?? ''} onChange={one('project')} className="input w-auto py-1.5">
          <option value="">{w('Any project')}</option>{settings.projects.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
        </select>
        <select aria-label={w('Assignee')} value={f.assignee.length === 1 ? String(f.assignee[0]) : ''} onChange={(e) => change({ assignee: e.target.value ? [Number(e.target.value)] : [] })} className="input w-auto py-1.5">
          <option value="">{w('Anyone')}</option><option value="0">{w('Unassigned')}</option>
          {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        <label className="flex items-center gap-1 text-xs text-slate-600">From<input type="date" value={f.date_from} onChange={(e) => change({ date_from: e.target.value })} className="input w-auto py-1" /></label>
        <label className="flex items-center gap-1 text-xs text-slate-600">To<input type="date" value={f.date_to} onChange={(e) => change({ date_to: e.target.value })} className="input w-auto py-1" /></label>
        <select aria-label={w('Escalated')} value={f.escalated} onChange={(e) => change({ escalated: e.target.value as TicketFilter['escalated'] })} className="input w-auto py-1.5">
          <option value="">{w('Escalated or not')}</option><option value="true">{w('Escalated')}</option><option value="false">{w('Not escalated')}</option>
        </select>
        {(filtered || search) && <Button size="sm" variant="ghost" onClick={() => { setSearch(''); setF({ ...EMPTY_FILTER, sort: f.sort, desc: f.desc }); }}>Clear</Button>}
      </div>

      {note && <p role="status" className="text-sm text-green-700">{note}</p>}
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      {!data && !loadErr && <Loading />}
      {data && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-portal">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
              <tr>
                {COLUMNS.map(([key, label]) => (
                  <th key={label} scope="col" className="px-3 py-2 font-semibold" aria-sort={f.sort === key ? (f.desc ? 'descending' : 'ascending') : undefined}>
                    {key ? <button onClick={() => setF(nextSort(f, key))} className="uppercase hover:text-portal-ink">{w(label)}{f.sort === key ? (f.desc ? ' ↓' : ' ↑') : ''}</button> : w(label)}
                  </th>
                ))}
                <th scope="col" className="px-3 py-2"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {data.items.length === 0 && (
                <tr><td colSpan={COLUMNS.length + 1} className="px-3 py-8 text-center text-slate-500">{filtered || search ? 'No ticket matches these filters.' : 'No tickets yet. Raise the first one.'}</td></tr>
              )}
              {data.items.map((t) => {
                const done = isDone(settings, t.status);
                const late = slaState(t.resolution_due, t.done_at) === 'breached';
                const mine = t.assignees.some((p) => p.id === me.id);
                return (
                  <tr key={t.id} onClick={() => setOpenId(t.id)} className="cursor-pointer border-t border-slate-100 align-top hover:bg-slate-50">
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-xs font-semibold text-portal-ink">{t.label}</td>
                    <td className="px-3 py-2">
                      {/* A real button too, so the keyboard can open it (the row click is for the mouse) */}
                      <button onClick={(e) => { e.stopPropagation(); setOpenId(t.id); }} className={`text-left font-medium hover:underline ${done ? 'text-slate-400' : 'text-portal-ink'}`}>{t.title}</button>
                      <div className="mt-0.5 flex flex-wrap gap-1">
                        {t.escalated && <Chip tone="bad">{w('Escalated')}</Chip>}
                        {late && !done && <Chip tone="warn">{w('Past SLA')}</Chip>}
                        {t.source === 'report' && <Chip tone="info">{w('Reported problem')}</Chip>}
                        {t.source === 'board' && <Chip tone="info">{w('Order board')}</Chip>}
                        {t.source === 'lead' && <Chip tone="info">{w('Lead')}</Chip>}
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-3 py-2"><Chip tone={done ? 'ok' : 'plain'}>{w(t.status)}</Chip></td>
                    <td className="whitespace-nowrap px-3 py-2"><Chip tone={settings.severities.find((s) => s.key === t.severity)?.p1 ? 'bad' : 'plain'}>{w(t.severity)}</Chip></td>
                    <td className="whitespace-nowrap px-3 py-2">{w(t.kind)}</td>
                    <td className="whitespace-nowrap px-3 py-2">{w(t.project)}{t.sub_project ? <span className="text-slate-500"> · {w(t.sub_project)}</span> : null}</td>
                    <td className="px-3 py-2">{t.assignees.length ? t.assignees.map((p) => p.name).join(', ') : <span className="text-slate-400">{w('Unassigned')}</span>}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-xs text-slate-500">{fmtIST(t.created_at)}{t.created_by ? <div>{t.created_by.name}</div> : null}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-right">
                      {!mine && !done && <Button size="sm" onClick={(e) => { e.stopPropagation(); setTaking(t); }}>{w('Take it')}</Button>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="flex items-center justify-between border-t border-slate-100 px-3 py-2 text-xs text-slate-600">
            <span>{data.total} {data.total === 1 ? 'ticket' : 'tickets'}</span>
            <div className="flex items-center gap-2">
              <Button size="sm" disabled={f.page <= 1} onClick={() => setF({ ...f, page: f.page - 1 })}>Previous</Button>
              <span>Page {f.page} of {pages}</span>
              <Button size="sm" disabled={f.page >= pages} onClick={() => setF({ ...f, page: f.page + 1 })}>Next</Button>
            </div>
          </div>
        </div>
      )}

      {openId !== null && (
        // key: a fresh panel for each ticket, so nothing typed on one (comment, edit) carries to another
        <TicketPanel key={openId} id={openId} settings={settings} people={people} onChanged={load} onClose={() => setOpenId(null)} onOpen={setOpenId} />
      )}
      {creating && (
        <NewTicket settings={settings} people={people} onClose={() => setCreating(false)}
          onDone={(t) => { setCreating(false); setNote(`${t.label} raised.`); load(); setOpenId(t.id); }} />
      )}
      {taking && (
        <ReasonDialog title={`${w('Take it')}: ${taking.label}`} action={w('Take it')} onClose={() => setTaking(null)}
          onSend={async (reason) => {
            await api(`/tickets/${taking.id}/take`, { method: 'POST', body: { reason } });
            setNote(`${taking.label} is now yours too.`);
            load();
          }} />
      )}
    </div>
  );
}
