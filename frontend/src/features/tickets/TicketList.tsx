'use client';
// Tasks & Track: every ticket, for everyone (the Dec 2026 redesign, the agreed prototype). Quick-filter cards (open,
// past SLA, unassigned, mine), status tabs with All, search, From / To as calendar buttons, one Filters button with
// the active filters as chips, and a sortable table: no Title column (the title shows when the row is pointed at
// and in the panel), Response and Resolution SLA, assignees as two-letter circles. All words can be renamed by the
// super admin (word()); the lists (statuses, severities, types, projects) are the super admin's too.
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
  EMPTY_FILTER, initials, isDone, nextSort, slaCell, ticketQuery, word,
  type Ticket, type TicketFilter, type TicketPage, type TicketSettings,
} from './tickets';

const COLUMNS: [string, string][] = [
  ['number', 'Ticket'], ['status', 'Status'], ['severity', 'Severity'], ['kind', 'Type'], ['project', 'Project'],
  ['', 'Assignees'], ['', 'Response SLA'], ['', 'Resolution SLA'], ['created', 'Created'],
];
const SHOWN_PEOPLE = 3; // circles in a row; more show as "+2"

const CAL = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></svg>;
const SLIDERS = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M4 6h16M7 12h10M10 18h4" /></svg>;
const SEARCH = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>;
const CROSS = <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>;
const ARROW = <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>;

const SLA_TEXT = { met: 'text-emerald-700', breached: 'text-red-700', due: 'text-amber-700' } as const;

function ticketId(raw: string | null): number | null {
  const v = Number(raw);
  return raw && Number.isInteger(v) && v > 0 && v < 2 ** 31 ? v : null;
}

/** "2026-12-13" as "13 Dec 2026" (a date the person picked, no time zone in it) */
function dayText(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
}

function SlaCell({ due, end }: { due: string | null; end: string | null }) {
  const c = slaCell(due, end);
  if (!c || !due) return <span className="text-slate-400">—</span>;
  return (
    <>
      <div className={`font-semibold ${SLA_TEXT[c.state]}`}>{c.text}</div>
      <div className="mt-0.5 text-xs text-slate-500">{fmtIST(due)}</div>
    </>
  );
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
  // One small box open at a time: a date (From / To) or the filters
  const [pop, setPop] = useState<'from' | 'to' | 'filters' | null>(null);
  const popRef = useRef<HTMLDivElement>(null);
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

  // The open box closes on a click outside it or Escape (Escape doesn't also close a ticket panel behind it)
  useEffect(() => {
    if (!pop) return;
    const out = (e: MouseEvent) => { if (popRef.current && !popRef.current.contains(e.target as Node)) setPop(null); };
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setPop(null); } };
    document.addEventListener('mousedown', out);
    document.addEventListener('keydown', esc, true);
    return () => { document.removeEventListener('mousedown', out); document.removeEventListener('keydown', esc, true); };
  }, [pop]);

  const change = (patch: Partial<TicketFilter>) => setF({ ...f, ...patch, page: 1 });
  const clearAll = () => { setSearch(''); setPop(null); setF({ ...EMPTY_FILTER, sort: f.sort, desc: f.desc, size: f.size }); };
  const filtered = JSON.stringify({ ...f, sort: '', desc: true, size: 0, page: 0 }) !== JSON.stringify({ ...EMPTY_FILTER, sort: '', desc: true, size: 0, page: 0 });

  // Retry here asks for the list again too (it may have failed with the settings)
  if (loadErr && !settings) return <LoadError error={loadErr} onRetry={() => { loadSettings(); load(); }} />;
  if (!settings) return <Loading />;

  const c = data?.counts;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.size)) : 1;
  const name = (id: number) => (id === 0 ? w('Unassigned') : people.find((p) => p.id === id)?.name ?? `#${id}`);

  // The cards count open tickets only, so picking one also keeps the list to the open statuses
  const openKeys = settings.statuses.filter((s) => !s.done).map((s) => s.key);
  const same = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));
  // Lit only when the list is exactly what the card counts (open tickets, nothing else narrowing it)
  const onlyOpen = JSON.stringify({ ...f, sort: '', desc: true, page: 1, size: 0 }) === JSON.stringify({ ...EMPTY_FILTER, sort: '', desc: true, page: 1, size: 0, status: openKeys }) && !search;
  const cards: { label: string; hint: string; n: number | undefined; on: boolean; tone: string; go?: () => void }[] = [
    { label: 'Open', hint: 'Not yet resolved', n: c?.open, on: onlyOpen, tone: 'text-portal-ink',
      // Clears search and every other filter, so the list shows what the card counts
      go: () => { setSearch(''); setF({ ...EMPTY_FILTER, sort: f.sort, desc: f.desc, size: f.size, status: onlyOpen ? [] : openKeys }); } },
    // Counted on the server; the list has no "past SLA" filter yet, so this card only counts
    { label: 'Past SLA', hint: 'Need attention now', n: c?.breached, on: false, tone: c?.breached ? 'text-red-700' : 'text-portal-ink' },
    { label: 'Unassigned', hint: 'No one working on it', n: c?.unassigned, on: same(f.status, openKeys) && f.assignee.length === 1 && f.assignee[0] === 0, tone: 'text-amber-700',
      go: () => change({ assignee: [0], status: openKeys }) },
    { label: 'Mine', hint: 'Assigned to you', n: c?.mine, on: same(f.status, openKeys) && f.assignee.length === 1 && f.assignee[0] === me.id, tone: 'text-blue-700',
      go: () => change({ assignee: [me.id], status: openKeys }) },
  ];

  // Status tabs: All, then each status; one at a time (the Open card picks all the open ones: no tab is lit then)
  const allCount = c ? Object.values(c.by_status).reduce((a, b) => a + b, 0) : undefined;
  const tabs: { key: string; label: string; n: number | undefined; on: boolean }[] = [
    { key: '', label: w('All'), n: allCount, on: f.status.length === 0 },
    ...settings.statuses.map((s) => ({ key: s.key, label: w(s.key), n: c?.by_status[s.key] ?? 0, on: f.status.length === 1 && f.status[0] === s.key })),
  ];

  // Every filter that is on, as a chip that takes it off
  const chips: { text: string; off: () => void }[] = [];
  if (f.status.length > 1 || (f.status.length === 1 && !tabs.some((t) => t.on && t.key))) chips.push({ text: onlyOpen ? w('Open') : f.status.map(w).join(', '), off: () => change({ status: [] }) });
  for (const k of ['severity', 'kind', 'project'] as const) for (const v of f[k]) chips.push({ text: w(v), off: () => change({ [k]: f[k].filter((x) => x !== v) }) });
  for (const id of f.assignee) chips.push({ text: id === me.id ? w('Mine') : name(id), off: () => change({ assignee: f.assignee.filter((x) => x !== id) }) });
  if (f.date_from) chips.push({ text: `From ${dayText(f.date_from)}`, off: () => change({ date_from: '' }) });
  if (f.date_to) chips.push({ text: `To ${dayText(f.date_to)}`, off: () => change({ date_to: '' }) });
  if (f.escalated) chips.push({ text: f.escalated === 'true' ? w('Escalated') : w('Not escalated'), off: () => change({ escalated: '' }) });
  const inBox = f.severity.length + f.kind.length + f.project.length + f.assignee.length + (f.escalated ? 1 : 0);

  const one = (k: 'severity' | 'kind' | 'project') => (e: React.ChangeEvent<HTMLSelectElement>) => change({ [k]: e.target.value ? [e.target.value] : [] });
  const iconBtn = (on: boolean) =>
    `relative inline-flex h-11 items-center justify-center gap-2 rounded-[10px] border px-3 text-sm font-semibold transition ${on ? 'border-portal-gold bg-amber-50 text-amber-800' : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:text-portal-ink'}`;
  const dateKey = pop === 'from' ? 'date_from' : 'date_to';

  return (
    <div className="space-y-5">
      <PageTitle title={w('Tasks & Track')} sub="Every ticket, for everyone. Times in IST.">
        <Button variant="primary" onClick={() => setCreating(true)}>+ {w('New ticket')}</Button>
      </PageTitle>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {cards.map((k) => (
          <button key={k.label} onClick={k.go} disabled={!k.go} aria-pressed={k.go ? k.on : undefined}
            className={`flex flex-col gap-1 rounded-2xl border bg-white p-4 text-left shadow-portal transition disabled:cursor-default ${k.on ? 'border-portal-gold ring-2 ring-portal-gold/30' : 'border-slate-200 enabled:hover:border-slate-300'}`}>
            <span className="text-sm font-medium text-slate-600">{w(k.label)}</span>
            <span className={`text-3xl font-bold leading-tight ${k.tone}`}>{k.n ?? '–'}</span>
            <span className="text-xs text-slate-500">{w(k.hint)}</span>
          </button>
        ))}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white shadow-portal">
        <div className="flex flex-wrap gap-1.5 border-b border-slate-100 px-4 py-3" role="group" aria-label={w('Status')}>
          {tabs.map((t) => (
            <button key={t.key || 'all'} aria-pressed={t.on} onClick={() => change({ status: t.key ? [t.key] : [] })}
              className={`inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-sm font-semibold transition ${t.on ? 'bg-portal-navy text-white' : 'text-slate-600 hover:bg-slate-100 hover:text-portal-ink'}`}>
              {t.label}<span className={`rounded-full px-1.5 text-xs ${t.on ? 'bg-white/15 text-white' : 'bg-slate-100 text-slate-500'}`}>{t.n ?? '–'}</span>
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 px-4 py-3.5">
          <label className="flex h-11 min-w-[16rem] flex-1 items-center gap-2 rounded-[10px] border border-slate-200 bg-white px-3 text-slate-400 focus-within:border-portal-gold">
            {SEARCH}
            <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} aria-label="Search tickets"
              placeholder={`Search title, ${settings.prefix}number, project or person`} className="w-full bg-transparent text-sm text-portal-ink outline-none placeholder:text-slate-400" />
          </label>
          <div ref={popRef} className="relative flex gap-2">
            {(['from', 'to'] as const).map((k) => {
              const v = k === 'from' ? f.date_from : f.date_to;
              const label = k === 'from' ? 'From date' : 'To date';
              return (
                <button key={k} type="button" aria-label={v ? `${label}: ${dayText(v)}` : label} title={v ? `${label}: ${dayText(v)}` : label}
                  aria-expanded={pop === k} onClick={() => setPop(pop === k ? null : k)} className={`${iconBtn(Boolean(v))} w-11 px-0`}>
                  {CAL}{v && <span aria-hidden className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-portal-gold" />}
                </button>
              );
            })}
            <button type="button" aria-expanded={pop === 'filters'} onClick={() => setPop(pop === 'filters' ? null : 'filters')} className={iconBtn(inBox > 0)}>
              {SLIDERS}Filters{inBox > 0 && <span className="rounded-full bg-portal-gold px-1.5 text-xs text-portal-ink">{inBox}</span>}
            </button>

            {(pop === 'from' || pop === 'to') && (
              <div role="dialog" aria-label={pop === 'from' ? 'From date' : 'To date'} className="absolute right-0 top-12 z-20 flex w-64 flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xl">
                <div className="text-sm font-semibold text-portal-ink">{pop === 'from' ? 'From date' : 'To date'}</div>
                <input type="date" autoFocus aria-label={pop === 'from' ? 'From date' : 'To date'} value={f[dateKey]}
                  min={pop === 'to' ? f.date_from || undefined : undefined} max={pop === 'from' ? f.date_to || undefined : undefined}
                  onChange={(e) => change({ [dateKey]: e.target.value })} className="input h-11" />
                <div className="flex justify-between">
                  <button type="button" onClick={() => change({ [dateKey]: '' })} className="text-sm text-slate-500 hover:text-portal-ink">Clear</button>
                  <Button size="sm" variant="dark" onClick={() => setPop(null)}>Done</Button>
                </div>
              </div>
            )}

            {pop === 'filters' && (
              <div role="dialog" aria-label="Filter tickets" className="absolute right-0 top-12 z-20 flex w-72 flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xl">
                <div className="text-sm font-semibold text-portal-ink">Filter tickets</div>
                <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">{w('Severity')}
                  <select value={f.severity[0] ?? ''} onChange={one('severity')} className="input h-10 py-1.5">
                    <option value="">{w('Any severity')}</option>{settings.severities.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">{w('Type')}
                  <select value={f.kind[0] ?? ''} onChange={one('kind')} className="input h-10 py-1.5">
                    <option value="">{w('Any type')}</option>{settings.types.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">{w('Project')}
                  <select value={f.project[0] ?? ''} onChange={one('project')} className="input h-10 py-1.5">
                    <option value="">{w('Any project')}</option>{settings.projects.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">{w('Assignee')}
                  <select value={f.assignee.length === 1 ? String(f.assignee[0]) : ''} onChange={(e) => change({ assignee: e.target.value ? [Number(e.target.value)] : [] })} className="input h-10 py-1.5">
                    <option value="">{w('Anyone')}</option><option value="0">{w('Unassigned')}</option>
                    {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-xs font-medium text-slate-600">{w('Escalated')}
                  <select value={f.escalated} onChange={(e) => change({ escalated: e.target.value as TicketFilter['escalated'] })} className="input h-10 py-1.5">
                    <option value="">{w('Escalated or not')}</option><option value="true">{w('Escalated')}</option><option value="false">{w('Not escalated')}</option>
                  </select>
                </label>
                <div className="flex items-center justify-between pt-1">
                  <button type="button" onClick={clearAll} className="text-sm text-slate-500 hover:text-portal-ink">Clear all</button>
                  <Button size="sm" variant="dark" onClick={() => setPop(null)}>Show {data ? `${data.total} ${data.total === 1 ? 'ticket' : 'tickets'}` : 'tickets'}</Button>
                </div>
              </div>
            )}
          </div>
        </div>

        {(chips.length > 0 || search) && (
          <div className="flex flex-wrap items-center gap-2 px-4 pb-3.5">
            {chips.map((x) => (
              <button key={x.text} type="button" onClick={x.off} aria-label={`Remove filter ${x.text}`}
                className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-sm font-medium text-amber-800 hover:border-amber-300">
                {x.text}{CROSS}
              </button>
            ))}
            {(filtered || search) && <button type="button" onClick={clearAll} className="px-1.5 text-sm text-slate-500 underline hover:text-portal-ink">Clear all</button>}
          </div>
        )}

        {note && <p role="status" className="px-4 pb-3 text-sm text-green-700">{note}</p>}
        {loadErr != null && <div className="px-4 pb-4"><LoadError error={loadErr} onRetry={load} /></div>}
        {!data && !loadErr && <Loading />}
        {data && (
          <>
            <div className="overflow-x-auto border-t border-slate-100">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs text-slate-500">
                  <tr>
                    {COLUMNS.map(([key, label], i) => (
                      <th key={label} scope="col" className={`py-3 font-semibold ${i === 0 ? 'px-4' : 'px-2'}`} aria-sort={key && f.sort === key ? (f.desc ? 'descending' : 'ascending') : undefined}>
                        {key ? <button onClick={() => setF(nextSort(f, key))} className="font-semibold hover:text-portal-ink">{w(label)}{f.sort === key ? (f.desc ? ' ↓' : ' ↑') : ''}</button> : w(label)}
                      </th>
                    ))}
                    <th scope="col" className="px-4 py-3"><span className="sr-only">Open</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.length === 0 && (
                    <tr><td colSpan={COLUMNS.length + 1} className="px-4 py-12 text-center text-slate-500">
                      {filtered || search
                        ? <>No ticket matches these filters. <button type="button" onClick={clearAll} className="font-semibold text-amber-700 underline">Clear filters</button></>
                        : 'No tickets yet. Raise the first one.'}
                    </td></tr>
                  )}
                  {data.items.map((t) => {
                    const done = isDone(settings, t.status);
                    const mine = t.assignees.some((p) => p.id === me.id);
                    const p1 = settings.severities.find((s) => s.key === t.severity)?.p1;
                    const more = t.assignees.length - SHOWN_PEOPLE;
                    return (
                      // title: the ticket's title shows when the row is pointed at (no Title column)
                      <tr key={t.id} title={t.title} onClick={() => setOpenId(t.id)} className="group cursor-pointer border-t border-slate-100 transition hover:bg-amber-50/60">
                        <td className="whitespace-nowrap px-4 py-3.5">
                          {/* A real button, named with the title, so the keyboard and screen readers can open it */}
                          <button onClick={(e) => { e.stopPropagation(); setOpenId(t.id); }} aria-label={`${t.label}: ${t.title}`}
                            className={`font-mono text-[13.5px] font-semibold hover:underline ${done ? 'text-slate-400' : 'text-portal-ink'}`}>{t.label}</button>
                          <div className="mt-1 flex flex-wrap gap-1">
                            {t.escalated && <Chip tone="bad">{w('Escalated')}</Chip>}
                            {t.source === 'report' && <Chip tone="info">{w('Reported problem')}</Chip>}
                            {t.source === 'board' && <Chip tone="info">{w('Order board')}</Chip>}
                            {t.source === 'lead' && <Chip tone="info">{w('Lead')}</Chip>}
                          </div>
                        </td>
                        <td className="whitespace-nowrap px-2 py-3.5"><Chip tone={done ? 'ok' : 'plain'}>{w(t.status)}</Chip></td>
                        <td className="whitespace-nowrap px-2 py-3.5">
                          <span aria-hidden className={`mr-2 inline-block h-2.5 w-2.5 rounded-full ${p1 ? 'bg-red-600' : 'bg-slate-400'}`} />{w(t.severity)}
                        </td>
                        <td className="whitespace-nowrap px-2 py-3.5 text-slate-700">{w(t.kind)}</td>
                        <td className="px-2 py-3.5 text-[13px] text-slate-700">{w(t.project)}{t.sub_project ? <span className="text-slate-500"> · {w(t.sub_project)}</span> : null}</td>
                        <td className="px-2 py-3.5">
                          {t.assignees.length ? (
                            <div className="flex items-center">
                              {t.assignees.slice(0, SHOWN_PEOPLE).map((p, i) => (
                                <span key={p.id} title={p.name} aria-label={p.name} role="img"
                                  className={`inline-flex h-8 w-8 items-center justify-center rounded-full border-2 border-white bg-slate-200 text-[11px] font-bold text-slate-700 ${i ? '-ml-2' : ''}`}>{initials(p.name)}</span>
                              ))}
                              {more > 0 && <span title={t.assignees.slice(SHOWN_PEOPLE).map((p) => p.name).join(', ')} className="-ml-2 inline-flex h-8 min-w-8 items-center justify-center rounded-full border-2 border-white bg-slate-100 px-1 text-[11px] font-bold text-slate-600">+{more}</span>}
                            </div>
                          ) : <span className="text-[13px] font-medium text-amber-700">{w('No one yet')}</span>}
                        </td>
                        <td className="whitespace-nowrap px-2 py-3.5">
                          {/* Only a reply from someone other than the raiser meets it (the server's rule), never closing it */}
                          {!t.first_response_at && t.done_at && t.response_due
                            ? <><div className="font-semibold text-slate-500">No reply</div><div className="mt-0.5 text-xs text-slate-500">{fmtIST(t.response_due)}</div></>
                            : <SlaCell due={t.response_due} end={t.first_response_at} />}
                        </td>
                        <td className="whitespace-nowrap px-2 py-3.5"><SlaCell due={t.resolution_due} end={t.done_at} /></td>
                        <td className="min-w-[7.5rem] px-2 py-3.5 text-[13px]">
                          <div className="whitespace-nowrap text-slate-700">{fmtIST(t.created_at)}</div>
                          {t.created_by && <div className="text-slate-500">by {t.created_by.name}</div>}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3.5 text-right">
                          <div className="flex items-center justify-end gap-2">
                            {!mine && !done && <Button size="sm" onClick={(e) => { e.stopPropagation(); setTaking(t); }}>{w('Take it')}</Button>}
                            <span aria-hidden className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-400 transition group-hover:border-amber-300 group-hover:text-amber-700">{ARROW}</span>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-slate-100 px-4 py-2.5 text-xs text-slate-600">
              <span>{data.total} {data.total === 1 ? 'ticket' : 'tickets'}</span>
              <div className="flex items-center gap-2">
                <Button size="sm" disabled={f.page <= 1} onClick={() => setF({ ...f, page: f.page - 1 })}>Previous</Button>
                <span>Page {f.page} of {pages}</span>
                <Button size="sm" disabled={f.page >= pages} onClick={() => setF({ ...f, page: f.page + 1 })}>Next</Button>
              </div>
            </div>
          </>
        )}
      </div>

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
