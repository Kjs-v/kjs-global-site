'use client';
// The ticket's side panel: half the screen (⛶ makes it full screen), the rest of the page blurred behind it.
// Tabs: Details, Comments, Files, Links (with the link chat), Sub-tickets and Activity. Every change asks
// "Why?" (ReasonDialog) and shows in Activity with the reason.
import { useCallback, useEffect, useState } from 'react';
import { api, type Colleague } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { Button, Chip, fmtIST } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import PersonPicker from '@/shared/ui/PersonPicker';
import ReasonDialog from './ReasonDialog';
import Comments from './Comments';
import Links from './Links';
import SubTickets from './SubTickets';
import FileList from '@/shared/ui/FileList';
import {
  eventText, isDone, slaState, word,
  type Ticket, type TicketChange, type TicketEvent, type TicketSettings,
} from './tickets';

type Tab = 'Details' | 'Comments' | 'Files' | 'Links' | 'Sub-tickets' | 'Activity';
type Pending = { title: string; action: string; send: (reason: string) => Promise<void> };

export default function TicketPanel({ id, settings, people, onChanged, onClose, onOpen }: {
  id: number; settings: TicketSettings; people: Colleague[]; onChanged: () => void; onClose: () => void;
  onOpen: (id: number) => void; // open another ticket (a link, a sub-ticket, the parent)
}) {
  const me = useMe();
  const w = (x: string) => word(settings, x);
  const [t, setT] = useState<Ticket | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [tab, setTab] = useState<Tab>('Details');
  const [full, setFull] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const [dialog, setDialog] = useState(false); // a form open inside a tab (New sub-ticket): Escape is its own
  const [editing, setEditing] = useState<{ title: string; description: string } | null>(null);
  const [events, setEvents] = useState<TicketEvent[] | null>(null);

  const load = useCallback(() => {
    setErr(null);
    api<Ticket>(`/tickets/${id}`).then(setT).catch(setErr);
    api<TicketEvent[]>(`/tickets/${id}/events`).then(setEvents).catch(() => setEvents(null));
  }, [id]);
  useEffect(load, [load]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === 'Escape' && !pending && !dialog && !e.defaultPrevented && onClose();
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [pending, dialog, onClose]);

  /** Ask why, then send the change; on success reload this ticket and the list. */
  function ask(title: string, body: TicketChange, action = 'Save') {
    setPending({
      title, action,
      send: async (reason) => {
        const next = await api<Ticket>(`/tickets/${id}`, { method: 'PATCH', body: { ...body, reason } });
        setT((old) => ({ ...next, can_decide_files: old?.can_decide_files }));
        setEditing(null);
        load(); // GET again: who may decide file deletes follows the assignees (their managers)
        onChanged();
      },
    });
  }

  const tabs: Tab[] = (['Details', 'Comments', 'Files', 'Links', 'Sub-tickets', 'Activity'] as Tab[]).filter((x) => !settings.hidden_tabs.includes(x));
  const done = t ? isDone(settings, t.status) : false;
  const canDelete = me.permissions.includes('tickets.manage');
  const subs = settings.projects.find((p) => p.key === t?.project)?.subs ?? [];

  const select = (label: string, field: 'status' | 'severity' | 'kind' | 'project' | 'sub_project', options: string[], blank?: string) => t && (
    <div>
      <label className="label" htmlFor={`tp-${field}`}>{w(label)}</label>
      <select id={`tp-${field}`} value={t[field] ?? ''} className="input"
        onChange={(e) => {
          const v = e.target.value || null;
          ask(`${w(label)}: ${v ? w(v) : '—'}`, { [field]: v } as TicketChange);
        }}>
        {blank !== undefined && <option value="">{blank}</option>}
        {/* A value the super admin removed from the list still shows on old tickets */}
        {t[field] && !options.includes(t[field] as string) && <option value={t[field] as string}>{w(t[field] as string)}</option>}
        {options.map((o) => <option key={o} value={o}>{w(o)}</option>)}
      </select>
    </div>
  );

  const due = (label: string, at: string | null, metAt: string | null) => {
    const s = slaState(at, metAt);
    return (
      <div className="flex items-center justify-between gap-2 text-sm">
        <span className="text-slate-500">{w(label)}</span>
        <span className="flex items-center gap-2">{at ? fmtIST(at) : '—'}
          {s && <Chip tone={s === 'met' ? 'ok' : s === 'breached' ? 'bad' : 'info'}>{w(s === 'met' ? 'Met' : s === 'breached' ? 'Past SLA' : 'Due')}</Chip>}
        </span>
      </div>
    );
  };

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-slate-900/40 backdrop-blur-md" onMouseDown={(e) => e.target === e.currentTarget && !pending && !dialog && onClose()}>
      <aside role="dialog" aria-modal="true" aria-label={t ? `${t.label} ${t.title}` : 'Ticket'}
        className={`flex h-full flex-col bg-white shadow-2xl transition-[width] ${full ? 'w-full' : 'w-full md:w-1/2 md:min-w-[560px]'}`}>
        <header className="bg-portal-navy px-5 pt-4 text-white">
          <div className="flex items-start gap-3">
            <div className="min-w-0 flex-1">
              <div className="font-mono text-xs text-portal-gold-2">{t?.label ?? '…'}</div>
              <h2 className="truncate text-lg font-semibold">{t?.title ?? ''}</h2>
            </div>
            {t && <Chip tone={done ? 'ok' : 'plain'}>{w(t.status)}</Chip>}
            <button onClick={() => setFull(!full)} aria-label={full ? 'Half screen' : 'Full screen'} title={full ? 'Half screen' : 'Full screen'} className="rounded px-2 py-1 hover:bg-white/10">⛶</button>
            <button onClick={onClose} aria-label="Close" className="rounded px-2 py-1 hover:bg-white/10">✕</button>
          </div>
          <nav className="mt-3 flex gap-1" role="tablist">
            {tabs.map((x) => (
              <button key={x} role="tab" aria-selected={tab === x} onClick={() => setTab(x)}
                className={`rounded-t-lg px-4 py-2 text-sm font-semibold ${tab === x ? 'bg-white text-portal-ink shadow-[inset_0_3px_0_rgb(var(--portal-gold))]' : 'text-white/75 hover:bg-white/10 hover:text-white'}`}>
                {w(x)}
              </button>
            ))}
          </nav>
        </header>

        <div className="flex-1 overflow-y-auto p-5">
          {err != null && <LoadError error={err} onRetry={load} />}
          {!t && err == null && <Loading />}
          {t && tab === 'Details' && (
            <div className="grid gap-5 lg:grid-cols-[1fr_280px]">
              <section className="space-y-3">
                {editing ? (
                  <form className="space-y-2" onSubmit={(e) => {
                    e.preventDefault();
                    const body: TicketChange = {};
                    if (editing.title !== t.title) body.title = editing.title;
                    if (editing.description !== t.description) body.description = editing.description;
                    if (Object.keys(body).length) ask(w('Edit ticket'), body);
                    else setEditing(null);
                  }}>
                    <label className="label" htmlFor="tp-title">{w('Title')}</label>
                    <input id="tp-title" value={editing.title} maxLength={200} onChange={(e) => setEditing({ ...editing, title: e.target.value })} className="input" />
                    <label className="label" htmlFor="tp-desc">{w('Description')}</label>
                    <textarea id="tp-desc" rows={8} value={editing.description} maxLength={me.limits?.ticket_body_max ?? 5000} onChange={(e) => setEditing({ ...editing, description: e.target.value })} className="input" />
                    <div className="flex gap-2"><Button type="submit" variant="primary" size="sm">Save</Button><Button size="sm" onClick={() => setEditing(null)}>Cancel</Button></div>
                  </form>
                ) : (
                  <>
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">{w('Description')}</h3>
                      <Button size="sm" variant="ghost" onClick={() => setEditing({ title: t.title, description: t.description })}>Edit</Button>
                    </div>
                    <p className="whitespace-pre-wrap text-sm text-portal-ink">{t.description}</p>
                  </>
                )}
                <div className="space-y-1.5 rounded-lg border border-slate-200 p-3">
                  {due('Response due', t.response_due, t.first_response_at)}
                  {due('Resolution due', t.resolution_due, t.done_at)}
                  {t.parent_id && (
                    <div className="flex justify-between text-sm"><span className="text-slate-500">{w('Sub-ticket of')}</span>
                      <button onClick={() => onOpen(t.parent_id as number)} className="font-medium hover:underline">{w('Open parent')}</button></div>
                  )}
                  {(t.source === 'board' || t.source === 'lead') && t.page_path?.startsWith('/employee/') && (
                    <div className="flex justify-between text-sm"><span className="text-slate-500">{w('Came from')}</span>
                      <a href={t.page_path} className="font-medium hover:underline">{w(t.source === 'board' ? 'Open the order board' : 'Open the lead')}</a></div>
                  )}
                  <div className="flex justify-between text-sm"><span className="text-slate-500">{w('Raised by')}</span><span>{t.created_by?.name || '—'}</span></div>
                  <div className="flex justify-between text-sm"><span className="text-slate-500">{w('Created')}</span><span>{fmtIST(t.created_at)}</span></div>
                  {t.done_at && <div className="flex justify-between text-sm"><span className="text-slate-500">{w('Done')}</span><span>{fmtIST(t.done_at)}</span></div>}
                </div>
                {canDelete && (
                  <Button variant="danger" size="sm" onClick={() => setPending({
                    title: `${w('Delete ticket')} ${t.label}`, action: w('Delete'),
                    send: async (reason) => { await api(`/tickets/${id}`, { method: 'DELETE', body: { reason } }); onChanged(); onClose(); },
                  })}>{w('Delete ticket')}</Button>
                )}
              </section>

              <section className="space-y-3">
                {select('Status', 'status', settings.statuses.map((s) => s.key))}
                {select('Severity', 'severity', settings.severities.map((s) => s.key))}
                {select('Type', 'kind', settings.types.map((s) => s.key))}
                {select('Project', 'project', settings.projects.map((s) => s.key))}
                {(subs.length > 0 || t.sub_project) && select('Sub project', 'sub_project', subs, '—')}
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={t.escalated} onChange={(e) => ask(e.target.checked ? w('Escalate') : w('Remove escalation'), { escalated: e.target.checked })} />
                  {w('Escalated')}
                </label>
                <div>
                  <div className="label">{w('Assignees')}</div>
                  <div className="mb-2 flex flex-wrap gap-1.5">
                    {t.assignees.length === 0 && <span className="text-xs text-slate-500">{w('Unassigned')}</span>}
                    {t.assignees.map((p) => (
                      <span key={p.id} className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs">
                        {p.name}
                        <button aria-label={`Remove ${p.name}`} onClick={() => ask(`${w('Remove')} ${p.name}`, { remove_assignees: [p.id] }, w('Remove'))} className="text-slate-500 hover:text-red-700">✕</button>
                      </span>
                    ))}
                  </div>
                  <PersonPicker id="tp-add" people={people.filter((p) => !t.assignees.some((a) => a.id === p.id))} value="" emptyLabel="Add a person…"
                    onChange={(v) => { const p = people.find((x) => String(x.id) === v); if (p) ask(`${w('Assign')} ${p.name}`, { add_assignees: [p.id] }, w('Assign')); }} />
                  {!done && !t.assignees.some((a) => a.id === me.id) && (
                    <Button size="sm" className="mt-2" onClick={() => setPending({
                      title: `${w('Take it')}: ${t.label}`, action: w('Take it'),
                      send: async (reason) => { await api<Ticket>(`/tickets/${id}/take`, { method: 'POST', body: { reason } }); load(); onChanged(); },
                    })}>{w('Take it')}</Button>
                  )}
                </div>
              </section>
            </div>
          )}

          {t && tab === 'Comments' && <Comments ticketId={id} people={people} w={w} onChanged={() => { load(); onChanged(); }} />}
          {t && tab === 'Files' && (
            <div className="space-y-2">
              <p className="text-xs text-slate-500">{w('Deleting a file needs a manager to approve it.')}</p>
              <FileList ownerType="ticket" ownerId={String(id)} canDecide={Boolean(t.can_decide_files)} />
            </div>
          )}
          {t && tab === 'Links' && <Links ticketId={id} label={t.label} prefix={settings.prefix} w={w} onOpen={onOpen} onChanged={load} />}
          {t && tab === 'Sub-tickets' && <SubTickets ticketId={id} settings={settings} people={people} w={w} onOpen={onOpen} onChanged={() => { load(); onChanged(); }} onDialog={setDialog} />}
          {t && tab === 'Activity' && (
            <ol className="space-y-3">
              {events === null && <Loading />}
              {events?.map((e) => (
                <li key={e.id} className="border-l-2 border-slate-200 pl-3">
                  <div className="text-sm"><b>{e.actor?.name || 'System'}</b> {eventText(e, w, settings.prefix)}</div>
                  {e.reason && <div className="mt-0.5 text-sm italic text-slate-600">“{e.reason}”</div>}
                  <div className="text-xs text-slate-400">{fmtIST(e.created_at)}</div>
                </li>
              ))}
            </ol>
          )}
        </div>
      </aside>
      {pending && <ReasonDialog title={pending.title} action={pending.action} onSend={pending.send} onClose={() => setPending(null)} />}
    </div>
  );
}
