'use client';
// The ticket's side panel (the Dec 2026 redesign, the agreed prototype). It slides in from the right and back out,
// the whole page blurred behind it. About 70 of 100 of the screen wide (config/tickets.ini panel_width); the left
// edge drags between the smallest and largest width (or arrow keys), a button makes it full width, phones always
// get the whole screen. The width a person picks is kept in this browser.
// Top: the ticket number, the status as one button (a menu), the title. Tabs: Details, Comments, Files, Links,
// Sub-tickets, Activity. Footer: Delete and Done. Every change asks "Why?" (ReasonDialog) and shows in Activity.
// Drawn straight into <body> (a portal): the page's slide-in animation (a CSS transform) would otherwise squeeze
// the full-screen layer into the content area, leaving the top bar sharp and uncovered.
import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { api, type Colleague } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { Button, fmtIST } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import PersonPicker from '@/shared/ui/PersonPicker';
import ReasonDialog from './ReasonDialog';
import TicketEditForm from './TicketEditForm';
import Comments from './Comments';
import Links from './Links';
import SubTickets from './SubTickets';
import SlaText from './SlaText';
import FileList from '@/shared/ui/FileList';
import {
  clampWidth, eventText, initials, isDone, newest, panelWidths, ticketSla, widthAt, word,
  type Ticket, type TicketChange, type TicketEvent, type TicketSettings,
} from './tickets';

type Tab = 'Details' | 'Comments' | 'Files' | 'Links' | 'Sub-tickets' | 'Activity';
type Pending = { title: string; action: string; send: (reason: string) => Promise<void> };

const WIDTH_KEY = 'kjs-ticket-panel-width'; // the width this person dragged to, in this browser
const SLIDE_MS = 220; // the slide in and out (none when the person asked for less motion)
const KEY_STEP = 5; // arrow keys on the edge move it this much

const CHEVRON = <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>;
const TICK = <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" aria-hidden="true"><path d="M5 12l5 5L20 7" /></svg>;
const CROSS = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>;
const EXPAND = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" /></svg>;
const SHRINK = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" /></svg>;

const lessMotion = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

export default function TicketPanel({ id, settings, people, onChanged, onClose, onOpen }: {
  id: number; settings: TicketSettings; people: Colleague[]; onChanged: () => void; onClose: () => void;
  onOpen: (id: number) => void; // open another ticket (a link, a sub-ticket, the parent)
}) {
  const me = useMe();
  const w = (x: string) => word(settings, x);
  const sizes = panelWidths(me.limits);
  const [t, setT] = useState<Ticket | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [tab, setTab] = useState<Tab>('Details');
  const [full, setFull] = useState(false);
  const [width, setWidth] = useState(() => {
    try { return clampWidth(localStorage.getItem(WIDTH_KEY), sizes); } catch { return sizes.start; }
  });
  const [shown, setShown] = useState(false); // false: off to the right (before it slides in, and while closing)
  const [statusMenu, setStatusMenu] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const [dialog, setDialog] = useState(false); // a form open inside a tab (New sub-ticket): Escape is its own
  const [editing, setEditing] = useState(false); // the title / description form is open (TicketEditForm)
  const [events, setEvents] = useState<TicketEvent[] | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const closing = useRef(false);
  const closeTimer = useRef<number | undefined>(undefined);
  const stopDrag = useRef<(() => void) | null>(null);
  const order = useRef({ sent: 0, shown: 0 }); // the Comments badge: the newest request's count wins (newest())
  // Gone (another ticket took its place): no late close, no drag left listening
  useEffect(() => () => { window.clearTimeout(closeTimer.current); stopDrag.current?.(); }, []);

  const load = useCallback(() => {
    setErr(null);
    const n = ++order.current.sent;
    api<Ticket>(`/tickets/${id}`).then((x) => { const ok = newest(order.current, n); setT((old) => (ok || !old ? x : { ...x, unread_comments: old.unread_comments })); }).catch(setErr);
    api<TicketEvent[]>(`/tickets/${id}/events`).then(setEvents).catch(() => setEvents(null));
  }, [id]);
  useEffect(load, [load]);

  // The Comments tab showed comments up to `upto`: the answer is the real count (a comment since then still counts)
  const seen = useCallback((upto: number) => { const n = ++order.current.sent; api<{ unread_comments: number }>(`/tickets/${id}/comments/seen`, { method: 'POST', body: { upto } }).then((r) => { if (newest(order.current, n)) setT((old) => old && { ...old, unread_comments: r.unread_comments }); }).catch(() => {}); }, [id]);

  // Slide in on the next frame (so the browser sees it start off screen)
  useEffect(() => {
    const f = requestAnimationFrame(() => setShown(true));
    return () => cancelAnimationFrame(f);
  }, []);

  /** Slide out, then close (once, however many times it is asked) */
  const close = useCallback(() => {
    if (closing.current) return;
    closing.current = true;
    setShown(false);
    closeTimer.current = window.setTimeout(onClose, lessMotion() ? 0 : SLIDE_MS);
  }, [onClose]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || pending || dialog || e.defaultPrevented) return;
      if (statusMenu) setStatusMenu(false); // the menu first, the panel with the next Escape
      else close();
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [pending, dialog, statusMenu, close]);

  // The status menu closes on a click outside it
  useEffect(() => {
    if (!statusMenu) return;
    const out = (e: MouseEvent) => { if (menuRef.current && !menuRef.current.contains(e.target as Node)) setStatusMenu(false); };
    document.addEventListener('mousedown', out);
    return () => document.removeEventListener('mousedown', out);
  }, [statusMenu]);

  function keepWidth(v: number) {
    const x = clampWidth(v, sizes);
    setWidth(x);
    try { localStorage.setItem(WIDTH_KEY, String(x)); } catch { /* storage blocked: it just isn't kept */ }
  }

  function startDrag(e: React.PointerEvent<HTMLButtonElement>) {
    if (full) return;
    e.preventDefault();
    const edge = e.currentTarget;
    edge.setPointerCapture(e.pointerId);
    let last = width; // where the drag has got to
    const move = (m: PointerEvent) => { last = clampWidth(widthAt(m.clientX, window.innerWidth), sizes); setWidth(last); };
    const stop = () => {
      edge.removeEventListener('pointermove', move);
      edge.removeEventListener('pointerup', up);
      edge.removeEventListener('pointercancel', cancel);
      stopDrag.current = null;
    };
    const up = (u: PointerEvent) => { stop(); keepWidth(widthAt(u.clientX, window.innerWidth)); };
    // A cancelled drag (a system gesture, alt-tab) says nothing useful about where the pointer is (often 0): keep
    // where the drag had got to
    const cancel = () => { stop(); keepWidth(last); };
    edge.addEventListener('pointermove', move);
    edge.addEventListener('pointerup', up);
    edge.addEventListener('pointercancel', cancel);
    stopDrag.current = stop;
  }

  /** Ask why, then send the change; on success reload this ticket and the list. */
  function ask(title: string, body: TicketChange, action = 'Save', saved?: () => void) {
    setPending({
      title, action,
      send: async (reason) => {
        const next = await api<Ticket>(`/tickets/${id}`, { method: 'PATCH', body: { ...body, reason } });
        setT((old) => ({ ...next, can_decide_files: old?.can_decide_files, unread_comments: old?.unread_comments }));
        saved?.(); // the edit form's draft is forgotten once it is saved
        setEditing(false);
        load(); // GET again: who may decide file deletes follows the people on it (their managers)
        onChanged();
      },
    });
  }

  const tabs: Tab[] = (['Details', 'Comments', 'Files', 'Links', 'Sub-tickets', 'Activity'] as Tab[]).filter((x) => !settings.hidden_tabs.includes(x));
  const done = t ? isDone(settings, t.status) : false;
  const canDelete = me.permissions.includes('tickets.manage');
  const subs = settings.projects.find((p) => p.key === t?.project)?.subs ?? [];
  const statusKeys = settings.statuses.map((s) => s.key);

  const select = (label: string, field: 'severity' | 'kind' | 'project' | 'sub_project', options: string[], blank?: string) => t && (
    <label className="flex flex-col gap-1.5 text-sm font-medium text-slate-600">
      {w(label)}
      <select value={t[field] ?? ''} className="input h-11"
        onChange={(e) => {
          const v = e.target.value || null;
          ask(`${w(label)}: ${v ? w(v) : '—'}`, { [field]: v } as TicketChange);
        }}>
        {blank !== undefined && <option value="">{blank}</option>}
        {/* A value the super admin removed from the list still shows on old tickets */}
        {t[field] && !options.includes(t[field] as string) && <option value={t[field] as string}>{w(t[field] as string)}</option>}
        {options.map((o) => <option key={o} value={o}>{w(o)}</option>)}
      </select>
    </label>
  );

  const takeIt = () => t && setPending({
    title: `${w('Assign to me')}: ${t.label}`, action: w('Assign to me'),
    send: async (reason) => { await api<Ticket>(`/tickets/${id}/take`, { method: 'POST', body: { reason } }); load(); onChanged(); },
  });

  const slide = lessMotion() ? '' : 'transition-transform duration-200 ease-out';
  return createPortal(
    <div className="fixed inset-0 z-50 flex justify-end">
      {/* The whole page behind it, blurred; a click on it closes the panel */}
      <div aria-hidden className={`absolute inset-0 bg-slate-900/40 backdrop-blur-md ${lessMotion() ? '' : 'transition-opacity duration-200'} ${shown ? 'opacity-100' : 'opacity-0'}`}
        onMouseDown={() => {
          if (pending || dialog) return;
          if (statusMenu) setStatusMenu(false); // like Escape: the menu first, the panel with the next click
          else close();
        }} />
      <aside role="dialog" aria-modal="true" aria-label={t ? `${t.label} ${t.title}` : 'Ticket'}
        style={{ '--pw': `${full ? 100 : width}%` } as React.CSSProperties}
        className={`relative flex h-full w-full flex-col bg-white shadow-2xl md:w-[var(--pw)] ${slide} ${shown ? 'translate-x-0' : 'translate-x-full'}`}>
        {/* The left edge: drag, or arrow keys, to resize (not on phones, not at full width) */}
        {!full && sizes.min < sizes.max && (
          <button type="button" aria-label="Resize panel. Drag, or use the left and right arrow keys" title="Drag to resize"
            onPointerDown={startDrag}
            onKeyDown={(e) => {
              if (e.key === 'ArrowLeft') { e.preventDefault(); keepWidth(width + KEY_STEP); }
              if (e.key === 'ArrowRight') { e.preventDefault(); keepWidth(width - KEY_STEP); }
            }}
            className="group absolute inset-y-0 -left-1.5 z-10 hidden w-3 cursor-col-resize touch-none items-center justify-center focus-visible:outline-none md:flex">
            <span className="h-14 w-1.5 rounded-full bg-slate-300 transition group-hover:bg-portal-gold group-focus-visible:bg-portal-gold" />
          </button>
        )}

        <header className="bg-portal-navy px-6 pb-5 pt-4 text-white">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="rounded-md bg-white/10 px-2 py-1 font-mono text-sm font-semibold text-portal-gold-2">{t?.label ?? '…'}</span>
            {t && (
              <div ref={menuRef} className="relative">
                <button type="button" aria-haspopup="menu" aria-expanded={statusMenu} aria-label={`${w('Status')}: ${w(t.status)}. Click to change`}
                  onClick={() => setStatusMenu(!statusMenu)}
                  className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-sm font-semibold hover:bg-white/20">
                  <span aria-hidden className={`h-2 w-2 rounded-full ${done ? 'bg-emerald-400' : 'bg-portal-gold'}`} />{w(t.status)}{CHEVRON}
                </button>
                {statusMenu && (
                  <div role="menu" className="absolute left-0 top-11 z-20 w-56 rounded-xl border border-slate-200 bg-white p-1.5 text-portal-ink shadow-xl">
                    {/* A status the super admin removed still shows on an old ticket */}
                    {[...(statusKeys.includes(t.status) ? [] : [t.status]), ...statusKeys].map((k) => {
                      const on = k === t.status;
                      return (
                        <button key={k} type="button" role="menuitemradio" aria-checked={on} disabled={on}
                          onClick={() => { setStatusMenu(false); ask(`${w('Status')}: ${w(k)}`, { status: k }); }}
                          className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm ${on ? 'bg-slate-100 font-semibold' : 'hover:bg-slate-50'}`}>
                          <span aria-hidden className={`h-2 w-2 rounded-full ${isDone(settings, k) ? 'bg-emerald-500' : 'bg-amber-500'}`} />
                          <span className="flex-1">{w(k)}</span>{on && TICK}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
            {t?.escalated && <span className="rounded-full bg-red-500/20 px-2.5 py-1 text-xs font-semibold text-red-100">{w('Escalated')}</span>}
            {t?.source === 'report' && <span className="rounded-full bg-indigo-500/25 px-2.5 py-1 text-xs font-semibold text-indigo-100">{w('Reported problem')}</span>}
            <button type="button" onClick={() => setFull(!full)} aria-label={full ? 'Back to the panel width' : 'Full width'} title={full ? 'Back to the panel width' : 'Full width'}
              className="ml-auto hidden h-10 w-10 items-center justify-center rounded-[10px] border border-white/20 hover:bg-white/10 md:inline-flex">{full ? SHRINK : EXPAND}</button>
            <button type="button" onClick={close} aria-label="Close ticket"
              className="ml-auto inline-flex h-10 w-10 items-center justify-center rounded-[10px] border border-white/20 hover:bg-white/10 md:ml-0">{CROSS}</button>
          </div>
          <h2 className="mt-3.5 text-2xl font-bold leading-tight text-white">{t?.title ?? ''}</h2>
        </header>

        <div className="flex-1 overflow-y-auto">
          <nav className="flex flex-wrap gap-x-6 border-b border-slate-200 px-6 pt-1.5" role="tablist">
            {tabs.map((x) => (
              <button key={x} type="button" role="tab" aria-selected={tab === x} onClick={() => setTab(x)}
                className={`-mb-px border-b-2 py-3 text-sm font-semibold transition ${tab === x ? 'border-portal-gold text-portal-ink' : 'border-transparent text-slate-500 hover:text-portal-ink'}`}>
                {w(x)}
                {x === 'Comments' && tab !== 'Comments' && !!t?.unread_comments && (
                  <span className="ml-1.5 inline-flex min-w-5 items-center justify-center rounded-full bg-portal-gold px-1.5 text-xs font-bold leading-5 text-portal-ink">
                    {t.unread_comments}
                  </span>
                )}
              </button>
            ))}
          </nav>

          <div className="px-6 py-5">
            {err != null && <LoadError error={err} onRetry={load} />}
            {!t && err == null && <Loading />}
            {t && tab === 'Details' && (
              <div className="flex flex-wrap items-start gap-6">
                <section className="min-w-0 flex-[3_1_360px] space-y-3">
                  {editing ? (
                    <TicketEditForm id={id} title={t.title} description={t.description} maxLength={me.limits?.ticket_body_max ?? 5000} w={w}
                      onSave={(body, saved) => ask(w('Edit ticket'), body, 'Save', saved)} onCancel={() => setEditing(false)} />
                  ) : (
                    <>
                      <div className="flex items-center justify-between">
                        <h3 className="text-[15px] font-semibold text-portal-ink">{w('Description')}</h3>
                        <Button size="sm" onClick={() => setEditing(true)}>Edit</Button>
                      </div>
                      <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-slate-700">{t.description}</p>
                    </>
                  )}
                  {/* The SLA, as in the list: a ticket opened from a bell or an email may not be on the list's page */}
                  {(() => {
                    const sla = ticketSla(t);
                    return (sla.response || sla.resolution) && (
                      <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 p-3 text-sm">
                        <div><div className="mb-0.5 text-xs font-medium text-slate-500">{w('Response SLA')}</div><SlaText cell={sla.response} /></div>
                        <div><div className="mb-0.5 text-xs font-medium text-slate-500">{w('Resolution SLA')}</div><SlaText cell={sla.resolution} /></div>
                      </div>
                    );
                  })()}
                  {/* Who raised it and where it came from */}
                  <p className="flex flex-wrap gap-x-3 gap-y-1 border-t border-slate-100 pt-3 text-xs text-slate-500">
                    <span>{w('Raised by')} {t.created_by?.name || '—'} · {fmtIST(t.created_at)}</span>
                    {t.done_at && <span>{w('Done')} {fmtIST(t.done_at)}</span>}
                    {t.parent_id && <button type="button" onClick={() => onOpen(t.parent_id as number)} className="font-medium text-portal-ink hover:underline">{w('Open parent')}</button>}
                    {(t.source === 'board' || t.source === 'lead') && t.page_path?.startsWith('/employee/') && (
                      <a href={t.page_path} className="font-medium text-portal-ink hover:underline">{w(t.source === 'board' ? 'Open the order board' : 'Open the lead')}</a>
                    )}
                  </p>
                </section>

                <div className="flex min-w-0 flex-[2_1_300px] flex-col gap-4">
                  {/* One assignee at a time (or none); everyone linked to the ticket is a member (17 Dec) */}
                  <section className="rounded-2xl border border-slate-200 p-4">
                    <h3 className="mb-3 text-[15px] font-semibold text-portal-ink">{w('Assignee')}</h3>
                    {t.assignee ? (
                      <div className="flex items-center gap-2.5">
                        <span aria-hidden className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-[11px] font-bold text-slate-700">{initials(t.assignee.name)}</span>
                        <span className="min-w-0 flex-1 truncate text-[15px] font-medium">{t.assignee.name}{t.assignee.id === me.id && <span className="text-slate-500"> ({w('you')})</span>}</span>
                        <Button size="sm" onClick={() => ask(`${w('Unassign')} ${t.assignee?.name ?? ''}`, { assignee_id: null }, w('Unassign'))}>{w('Unassign')}</Button>
                      </div>
                    ) : <p className="text-sm text-amber-700">{w('No one is working on this yet.')}</p>}
                    <div className="mt-3 flex flex-wrap gap-2">
                      <div className="min-w-[10rem] flex-1">
                        <PersonPicker id="tp-assignee" people={people.filter((p) => p.id !== t.assignee?.id)} value=""
                          emptyLabel={t.assignee ? `${w('Give it to someone else')}…` : `${w('Assign to')}…`}
                          onChange={(v) => { const p = people.find((x) => String(x.id) === v); if (p) ask(`${w('Assign')} ${p.name}`, { assignee_id: p.id }, w('Assign')); }} />
                      </div>
                      {!done && t.assignee?.id !== me.id && <Button onClick={takeIt}>{w('Assign to me')}</Button>}
                    </div>

                    <h3 className="mb-2 mt-5 text-[15px] font-semibold text-portal-ink">{w('Members')}</h3>
                    <div className="flex flex-col gap-2">
                      {t.members.length === 0 && <p className="text-sm text-slate-500">{w('No members yet.')}</p>}
                      {t.members.map((p) => (
                        <div key={p.id} className="flex items-center gap-2.5">
                          <span aria-hidden className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-[10px] font-bold text-slate-600">{initials(p.name)}</span>
                          <span className="min-w-0 flex-1 truncate text-sm">{p.name}{p.id === me.id && <span className="text-slate-500"> ({w('you')})</span>}
                            {p.id === t.assignee?.id && <span className="text-slate-500"> · {w('Assignee')}</span>}</span>
                          {/* Taking off the assignee also leaves the ticket unassigned */}
                          <button type="button" aria-label={`${w('Remove')} ${p.name}`} title={`${w('Remove')} ${p.name}`}
                            onClick={() => ask(`${w('Remove')} ${p.name}`, { remove_members: [p.id] }, w('Remove'))}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-red-50 hover:text-red-700">{CROSS}</button>
                        </div>
                      ))}
                    </div>
                    <div className="mt-3">
                      <PersonPicker id="tp-add" people={people.filter((p) => !t.members.some((a) => a.id === p.id))} value="" emptyLabel={`+ ${w('Add a member')}`}
                        onChange={(v) => { const p = people.find((x) => String(x.id) === v); if (p) ask(`${w('Add')} ${p.name}`, { add_members: [p.id] }, w('Add')); }} />
                    </div>
                  </section>

                  <section className="flex flex-col gap-3 rounded-2xl border border-slate-200 p-4">
                    <h3 className="text-[15px] font-semibold text-portal-ink">{w('Details')}</h3>
                    {select('Severity', 'severity', settings.severities.map((s) => s.key))}
                    {select('Type', 'kind', settings.types.map((s) => s.key))}
                    {select('Project', 'project', settings.projects.map((s) => s.key))}
                    {(subs.length > 0 || t.sub_project) && select('Sub project', 'sub_project', subs, '—')}
                    <div className="flex items-center justify-between text-sm font-medium text-slate-600">
                      {w('Escalated')}
                      <button type="button" role="switch" aria-checked={t.escalated} aria-label={w('Escalated')}
                        onClick={() => ask(t.escalated ? w('Remove escalation') : w('Escalate'), { escalated: !t.escalated })}
                        className={`relative h-7 w-12 rounded-full transition ${t.escalated ? 'bg-red-600' : 'bg-slate-300'}`}>
                        <span aria-hidden className={`absolute top-1 h-5 w-5 rounded-full bg-white shadow transition-all ${t.escalated ? 'left-6' : 'left-1'}`} />
                      </button>
                    </div>
                  </section>
                </div>
              </div>
            )}

            {t && tab === 'Comments' && <Comments ticketId={id} people={people} w={w} onChanged={() => { load(); onChanged(); }} onSeen={seen} />}
            {t && tab === 'Files' && (
              <div className="space-y-2">
                <p className="text-xs text-slate-500">{w('Deleting a file needs a manager to approve it.')}</p>
                <FileList ownerType="ticket" ownerId={String(id)} canDecide={Boolean(t.can_decide_files)} />
              </div>
            )}
            {t && tab === 'Links' && <Links ticketId={id} label={t.label} prefix={settings.prefix} w={w} onOpen={onOpen} onChanged={load} />}
            {t && tab === 'Sub-tickets' && <SubTickets ticketId={id} settings={settings} people={people} w={w} onOpen={onOpen} onChanged={() => { load(); onChanged(); }} onDialog={setDialog} />}
            {t && tab === 'Activity' && (
              <ol className="max-w-3xl">
                {events === null && <Loading />}
                {events?.length === 0 && <li className="text-sm text-slate-500">Nothing yet.</li>}
                {events?.map((e) => (
                  <li key={e.id} className="flex gap-3.5 border-b border-slate-100 py-2.5 text-sm">
                    <span aria-hidden className="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full bg-amber-400" />
                    <div className="min-w-0 flex-1">
                      <b>{e.actor?.name || 'System'}</b> {eventText(e, w, settings.prefix)}
                      {e.reason && <div className="mt-0.5 italic text-slate-600">“{e.reason}”</div>}
                    </div>
                    <div className="whitespace-nowrap text-xs text-slate-500">{fmtIST(e.created_at)}</div>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>

        <footer className="flex items-center gap-3 border-t border-slate-200 px-6 py-3.5">
          {canDelete && t && (
            <Button variant="danger" onClick={() => setPending({
              title: `${w('Delete ticket')} ${t.label}`, action: w('Delete'),
              send: async (reason) => { await api(`/tickets/${id}`, { method: 'DELETE', body: { reason } }); onChanged(); close(); },
            })}>{w('Delete ticket')}</Button>
          )}
          <Button variant="dark" className="ml-auto" onClick={close}>{w('Done')}</Button>
        </footer>
      </aside>
      {pending && <ReasonDialog title={pending.title} action={pending.action} onSend={pending.send} onClose={() => setPending(null)} draftName={`ticket-reason-${id}-${pending.title}`} />}
    </div>,
    document.body,
  );
}
