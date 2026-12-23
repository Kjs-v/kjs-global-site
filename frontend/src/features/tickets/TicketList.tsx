'use client';
// Tasks & Track: every ticket, for everyone (the Dec 2026 redesign; list changes agreed 17 Dec). Quick-filter cards
// (open, past SLA, unassigned, mine), status tabs with All and a short pager on their right, a short search, then
// Severity, Type, Project and Assignee as drop-downs, an Escalated on/off button and From / To as calendar buttons, the active
// filters as chips, and a sortable table of 20 a page: Ticket, Title (cut with "…"), Status, Severity, Project,
// Assignee (one name), Response and Resolution SLA. The table fits a normal screen, menu open or closed (TABLE_MIN below);
// phones get cards (TicketCards), and the status tabs and drop-downs scroll sideways there. All words
// can be renamed by the super admin (word()); "Assign to me" is in the panel. The lists (statuses, severities, types,
// projects) are the super admin's too.
import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { api, type Colleague } from '@/shared/lib/api';
import { onGuide, type Guide } from '@/shared/lib/guide';
import { useMe } from '@/shared/lib/me';
import { Button, Chip, PageTitle } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import NewTicket from './NewTicket';
import TicketCards from './TicketCards';
import SlaText from './SlaText';
import TicketPanel from './TicketPanel';
import StatusChip from './StatusChip';
import {
  EMPTY_FILTER, isDone, nextSort, ticketQuery, ticketSla, word,
  type TicketFilter, type TicketPage, type TicketSettings,
} from './tickets';

// [sort key ('' = not sortable), header, width]. Short columns get a fixed width that fits their content, Project a
// share, and Title all that is left (cut with "…"). The table never gets narrower than TABLE_MIN: below that (a small
// laptop with the menu open) it scrolls sideways instead of drawing cells over each other.
const COLUMNS: [string, string, string][] = [
  ['number', 'Ticket', 'w-[6.5rem]'], ['', 'Title', ''], ['status', 'Status', 'w-[7rem]'], ['severity', 'Severity', 'w-[6rem]'],
  ['project', 'Project', 'w-[12%]'], ['', 'Assignee', 'w-[8.5rem]'], ['response_due', 'Response SLA', 'w-[7rem]'],
  ['resolution_due', 'Resolution SLA', 'w-[7rem]'],
];
const TABLE_MIN = 'min-w-[60.5rem]'; // the fixed columns + Project + about 10rem of title

const CAL = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" /></svg>;
const ESCALATE = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true"><path d="M7 11l5-5 5 5M7 18l5-5 5 5" /></svg>;
const BACK = <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M15 6l-6 6 6 6" /></svg>;
const SEARCH = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>;
const CROSS = <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>;
const ARROW = <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>;

function ticketId(raw: string | null): number | null {
  const v = Number(raw);
  return raw && Number.isInteger(v) && v > 0 && v < 2 ** 31 ? v : null;
}

/** "2026-12-13" as "13 Dec 2026" (a date the person picked, no time zone in it) */
function dayText(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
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
  const [guide, setGuide] = useState<Guide | null>(null); // KJS Bot's "Show me": the form fills itself in
  useEffect(() => onGuide('new-ticket', setGuide), []);
  const closeNew = () => { setCreating(false); setGuide(null); };
  // One small date box open at a time (From / To)
  const [pop, setPop] = useState<'from' | 'to' | null>(null);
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
  const one = (k: 'severity' | 'kind' | 'project') => (e: React.ChangeEvent<HTMLSelectElement>) => change({ [k]: e.target.value ? [e.target.value] : [] });
  const iconBtn = (on: boolean) =>
    `relative inline-flex h-11 items-center justify-center gap-2 rounded-[10px] border px-3 text-sm font-semibold transition ${on ? 'border-portal-gold bg-amber-50 text-amber-800' : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:text-portal-ink'}`;
  // A drop-down in the filter row: grows to fill the row, gold when it narrows the list
  const pick = (on: boolean) =>
    `input h-11 min-w-[8.5rem] flex-1 basis-36 py-1.5 text-sm font-semibold sm:max-w-[16rem] ${on ? '!border-portal-gold !bg-amber-50 text-amber-800' : 'text-slate-700'}`;
  const escOn = f.escalated === 'true';
  const dateKey = pop === 'from' ? 'date_from' : 'date_to';
  // Never backwards ("21–5 of 5" when tickets went away while on page 2): the empty page shows "5–5", Previous works
  const last = data ? Math.min(data.total, data.page * data.size) : 0;
  const first = data && data.total ? Math.min((data.page - 1) * data.size + 1, last) : 0;
  const empty = filtered || search
    ? <>No ticket matches these filters. <button type="button" onClick={clearAll} className="font-semibold text-amber-700 underline">Clear filters</button></>
    : 'No tickets yet. Raise the first one.';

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
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-3">
          {/* Phone: one line that scrolls sideways; wider screens wrap */}
          <div className="-mx-4 flex w-[calc(100%+2rem)] gap-1.5 overflow-x-auto px-4 md:mx-0 md:w-auto md:flex-wrap md:overflow-visible md:px-0" role="group" aria-label={w('Status')}>
          {tabs.map((t) => (
            <button key={t.key || 'all'} aria-pressed={t.on} onClick={() => change({ status: t.key ? [t.key] : [] })}
              className={`inline-flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full px-3.5 py-1.5 text-sm font-semibold transition ${t.on ? 'bg-portal-navy text-white' : 'text-slate-600 hover:bg-slate-100 hover:text-portal-ink'}`}>
              {t.label}<span className={`rounded-full px-1.5 text-xs ${t.on ? 'bg-white/15 text-white' : 'bg-slate-100 text-slate-500'}`}>{t.n ?? '–'}</span>
            </button>
          ))}
          </div>
          {data && (
            // The same pager as under the table, so the next page is one click away at the top too
            <div className="ml-auto flex items-center gap-2 text-xs text-slate-600">
              <span className="whitespace-nowrap">{first}–{last} of {data.total}</span>
              <Button size="sm" aria-label="Previous page" disabled={f.page <= 1} onClick={() => setF({ ...f, page: f.page - 1 })}>{BACK}</Button>
              <Button size="sm" aria-label="Next page" disabled={f.page >= pages} onClick={() => setF({ ...f, page: f.page + 1 })}>{ARROW}</Button>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-4 py-3.5">
          <label className="flex h-11 w-full items-center gap-2 rounded-[10px] border border-slate-200 bg-white px-3 text-slate-400 focus-within:border-portal-gold sm:w-72">
            {SEARCH}
            <input type="search" value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} aria-label="Search tickets"
              placeholder={`Search title or ${settings.prefix}number`} className="w-full bg-transparent text-sm text-portal-ink outline-none placeholder:text-slate-400" />
          </label>
          {/* Phone: the drop-downs and Escalated scroll sideways in one line (md:contents: no box on wider
              screens, they wrap with the row as before). The dates stay outside: a scrolling box would cut off
              their date box */}
          <div className="-mx-4 flex w-[calc(100%+2rem)] gap-2 overflow-x-auto px-4 md:contents">
          <select aria-label={w('Severity')} value={f.severity[0] ?? ''} onChange={one('severity')} className={pick(f.severity.length > 0)}>
            <option value="">{w('Severity')}</option>{settings.severities.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
          </select>
          <select aria-label={w('Type')} value={f.kind[0] ?? ''} onChange={one('kind')} className={pick(f.kind.length > 0)}>
            <option value="">{w('Type')}</option>{settings.types.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
          </select>
          <select aria-label={w('Project')} value={f.project[0] ?? ''} onChange={one('project')} className={pick(f.project.length > 0)}>
            <option value="">{w('Project')}</option>{settings.projects.map((s) => <option key={s.key} value={s.key}>{w(s.key)}</option>)}
          </select>
          <select aria-label={w('Assignee')} value={f.assignee.length === 1 ? String(f.assignee[0]) : ''} onChange={(e) => change({ assignee: e.target.value ? [Number(e.target.value)] : [] })} className={pick(f.assignee.length > 0)}>
            <option value="">{w('Assignee')}</option><option value="0">{w('Unassigned')}</option>
            {people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          {/* On: escalated tickets only. Off: escalated or not (the old "Not escalated" choice was dropped, 17 Dec) */}
          <button type="button" aria-label={w('Escalated')} aria-pressed={escOn} onClick={() => change({ escalated: escOn ? '' : 'true' })}
            className={`group ${iconBtn(escOn)} w-11 shrink-0 px-0`}>
            {ESCALATE}
            <span role="tooltip" className="pointer-events-none absolute left-1/2 top-12 z-20 hidden -translate-x-1/2 whitespace-nowrap rounded-md bg-portal-navy px-2 py-1 text-xs font-semibold text-white md:group-hover:block md:group-focus-visible:block">{w('Escalated')}</span>
          </button>
          </div>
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
            {(pop === 'from' || pop === 'to') && (
              <div role="dialog" aria-label={pop === 'from' ? 'From date' : 'To date'} className="absolute left-0 top-12 z-20 flex w-64 md:left-auto md:right-0 flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xl">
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
            {/* Fits the width on a normal screen, menu open or closed (the title is cut with "…"); only narrower than
                TABLE_MIN (a tablet, a small laptop with the menu open) does it scroll sideways. Phones get cards */}
            <div className="md:hidden">
              <TicketCards items={data.items} settings={settings} w={w} onOpen={setOpenId} empty={empty} />
            </div>
            <div className="hidden overflow-x-auto border-t border-slate-100 md:block">
              <table className={`w-full ${TABLE_MIN} table-fixed text-sm`}>
                <thead className="bg-slate-50 text-left text-xs text-slate-500">
                  <tr>
                    {COLUMNS.map(([key, label, width], i) => (
                      <th key={label} scope="col" className={`${width} py-3 font-semibold ${i === 0 ? 'px-3' : 'px-2'}`} aria-sort={key && f.sort === key ? (f.desc ? 'descending' : 'ascending') : undefined}>
                        {key ? <button onClick={() => setF(nextSort(f, key))} className="font-semibold hover:text-portal-ink">{w(label)}{f.sort === key ? (f.desc ? ' ↓' : ' ↑') : ''}</button> : w(label)}
                      </th>
                    ))}
                    <th scope="col" className="w-[2.5rem] py-3 pr-4"><span className="sr-only">Open</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.length === 0 && (
                    <tr><td colSpan={COLUMNS.length + 1} className="px-4 py-12 text-center text-slate-500">{empty}</td></tr>
                  )}
                  {data.items.map((t) => {
                    const done = isDone(settings, t.status);
                    const p1 = settings.severities.find((s) => s.key === t.severity)?.p1;
                    const sla = ticketSla(t);
                    return (
                      // title: the ticket's title shows when the row is pointed at (no Title column)
                      <tr key={t.id} title={t.title} onClick={() => setOpenId(t.id)} className={`group cursor-pointer border-t border-slate-100 transition hover:bg-amber-50/60 ${done ? 'bg-slate-50/60' : ''}`}>
                        <td className="px-3 py-3.5">
                          {/* A real button, named with the title, so the keyboard and screen readers can open it */}
                          <button onClick={(e) => { e.stopPropagation(); setOpenId(t.id); }} aria-label={`${t.label}: ${t.title}`}
                            className={`font-mono text-[13.5px] font-semibold hover:underline ${done ? 'text-slate-400' : 'text-portal-ink'}`}>{t.label}</button>
                          {/* Tags may wrap in this narrow column */}
                          <div className="mt-1 flex flex-wrap gap-1 [&_span]:whitespace-normal">
                            {t.escalated && <Chip tone="bad">{w('Escalated')}</Chip>}
                            {t.source === 'report' && <Chip tone="info">{w('Reported problem')}</Chip>}
                            {t.source === 'board' && <Chip tone="info">{w('Order board')}</Chip>}
                            {t.source === 'lead' && <Chip tone="info">{w('Lead')}</Chip>}
                          </div>
                        </td>
                        <td className={`truncate px-2 py-3.5 ${done ? 'text-slate-500' : 'font-medium text-portal-ink'}`}>{t.title}</td>
                        <td className="px-2 py-3.5 [&_span]:whitespace-normal"><StatusChip settings={settings} status={t.status} w={w} /></td>
                        <td className="px-2 py-3.5">
                          <span aria-hidden className={`mr-2 inline-block h-2.5 w-2.5 rounded-full ${p1 ? 'bg-red-600' : 'bg-slate-400'}`} />{w(t.severity)}
                        </td>
                        <td className="px-2 py-3.5 text-[13px] text-slate-700">{w(t.project)}{t.sub_project ? <span className="text-slate-500"> · {w(t.sub_project)}</span> : null}</td>
                        <td className="px-2 py-3.5">
                          {/* One assignee: the name (cut with "…"; members are in the panel) */}
                          {t.assignee
                            ? <div className="truncate text-[13px] font-medium text-slate-700" title={t.assignee.name}>{t.assignee.name}</div>
                            : <span className="text-[13px] font-medium text-amber-700">{w('No one yet')}</span>}
                        </td>
                        <td className="px-2 py-3.5"><SlaText cell={sla.response} /></td>
                        <td className="px-2 py-3.5"><SlaText cell={sla.resolution} /></td>
                        <td className="py-3.5 pr-4 text-right">
                          <span aria-hidden className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-400 transition group-hover:border-amber-300 group-hover:text-amber-700">{ARROW}</span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-4 py-2.5 text-xs text-slate-600">
              <span>{data.total ? `Showing ${first}–${last} of ${data.total}` : 0} {data.total === 1 ? 'ticket' : 'tickets'}</span>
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
      {(creating || guide) && (
        <NewTicket key={guide?.id ?? 0} settings={settings} people={people} guide={guide ?? undefined} onClose={closeNew}
          onDone={(t) => { closeNew(); setNote(`${t.label} raised.`); load(); setOpenId(t.id); }} />
      )}
    </div>
  );
}
