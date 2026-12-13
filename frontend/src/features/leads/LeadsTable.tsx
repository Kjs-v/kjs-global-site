'use client';
// Leads list used by "My day" (own + unassigned) and the admin "All leads" page (everyone's).
// Each card shows the SLA timer; logging a call/email or marking "contacted" stops the respond timer.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiFailure, type Colleague } from '@/shared/lib/api';
import { leadPages, type Lead, type LeadNote } from './api';
import { useOnUpdate } from '@/shared/lib/updates';
import { useMe } from '@/shared/lib/me';
import { EmptyState, fmtIST, Pill, Segmented } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { useNow } from '@/shared/lib/now';
import { leadSummary, ringShare } from './lead-timers';
import { useOutcomes } from './outcomes';

const SOURCE_LABEL: Record<string, string> = { enquiry_form: 'Enquiry', price_sheet: 'Price sheet', koko: 'Koko chat', website_offer: 'Website offer', gated: 'Gated form' };

/** A filter from the address (?status=new, ?sla=overdue: the overview's "Needs you" links), only a known value.
 * Read once when the table starts: it is only drawn in the browser (PortalShell waits for the account). */
function fromAddress(key: string, allowed: readonly string[]): string {
  if (typeof window === 'undefined') return '';
  const v = new URLSearchParams(window.location.search).get(key) ?? '';
  return allowed.includes(v) ? v : '';
}

export default function LeadsTable({ admin = false }: { admin?: boolean }) {
  const [leads, setLeads] = useState<Lead[] | null>(null);
  const [status, setStatus] = useState(() => fromAddress('status', ['new', 'contacted', 'closed']));
  // The SLA filter is an admin one (the select below): employees ignore ?sla=
  const [sla, setSla] = useState(() => (admin ? fromAddress('sla', ['overdue', 'due_soon', 'ok']) : ''));
  const [owner, setOwner] = useState('');
  const [staff, setStaff] = useState<Colleague[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [staffErr, setStaffErr] = useState<unknown>(null);
  const me = useMe();
  const size = (admin ? me.limits?.leads_page_admin : me.limits?.leads_page_employee) ?? (admin ? 500 : 200);
  const [pages, setPages] = useState(1); // "Load more" adds a page; a filter change starts again at 1
  const [more, setMore] = useState(false);
  useEffect(() => { setPages(1); }, [status, sla, owner]);
  // The address follows the filters (a reload keeps what is shown, not the link it came from); replaceState: no
  // new history entry and no page reload
  useEffect(() => {
    const u = new URL(window.location.href);
    for (const [k, v] of [['status', status], ['sla', sla]] as const) {
      if (v) u.searchParams.set(k, v); else u.searchParams.delete(k);
    }
    if (u.href !== window.location.href) window.history.replaceState(null, '', u); // null: Next updates its router too
  }, [status, sla]);

  // A failed refresh keeps the list already shown and puts the error with "Try again" above it.
  // Only the newest answer counts: a slower older one (e.g. before a filter change) can't replace it.
  const latest = useRef(0);
  const load = useCallback(() => {
    const mine = ++latest.current;
    setLoadErr(null);
    const qs = new URLSearchParams();
    if (status) qs.set('status', status);
    if (admin && sla) qs.set('sla', sla);
    if (admin && owner) qs.set('owner', owner);
    // The SLA filter already looks past one page (server side), so it has no "Load more"
    leadPages(admin ? '/admin/leads' : '/employee/leads', qs, sla ? 1 : pages, size)
      .then((r) => { if (mine === latest.current) { setLeads(r.rows); setMore(r.full && !sla); } })
      .catch((e) => { if (mine === latest.current) setLoadErr(e); });
  }, [status, sla, owner, admin, pages, size]);
  useEffect(() => {
    load();
  }, [load]);
  const loadStaff = useCallback(() => {
    setStaffErr(null);
    api<Colleague[]>('/employee/colleagues').then(setStaff).catch(setStaffErr);
  }, []);
  useEffect(() => {
    loadStaff();
  }, [loadStaff]);
  // New leads: reload as soon as the portal's 30-second check sees the number change
  useOnUpdate(me.id, (u) => u.leads?.changed, load); // a lead changed or arrived: reload
  // SLA timers move: refresh every minute, only while the tab is in front
  useEffect(() => {
    const t = setInterval(() => document.visibilityState === 'visible' && load(), 60_000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Segmented label="Lead status" value={status} onChange={setStatus}
          options={[{ key: '', label: 'All' }, { key: 'new', label: 'New' }, { key: 'contacted', label: 'Contacted' }, { key: 'closed', label: 'Closed' }]} />
        {admin && (
          <>
            <select value={sla} onChange={(e) => setSla(e.target.value)} className="input w-auto py-1">
              <option value="">Any SLA</option><option value="overdue">Overdue</option><option value="due_soon">Due soon</option><option value="ok">On time</option>
            </select>
            <select value={owner} onChange={(e) => setOwner(e.target.value)} className="input w-auto py-1">
              <option value="">Any owner</option>
              {staff.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </>
        )}
      </div>
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      {staffErr != null && <LoadError error={staffErr} onRetry={loadStaff} />}
      {leads === null && !loadErr && <Loading />}
      {!!leads?.length && <Summary leads={leads} more={more} />}
      {leads?.length === 0 && <EmptyState title="No leads here" text="New ones appear as soon as a visitor sends an enquiry or talks to Koko." />}
      {leads?.map((l) => (
        <div key={l.id} className={`space-y-2 rounded-2xl border bg-portal-card p-4 shadow-portal ${l.sla_state === 'overdue' ? 'border-red-300' : 'border-portal-line'}`}>
          <div className="flex flex-wrap items-center gap-2">
            <Pill value={l.status} />
            <TimerRing lead={l} />
            <Pill value={l.sla_state === 'done' ? 'closed' : l.sla_state} label={l.sla_label} />
            <span className="font-semibold text-portal-ink">{l.name}</span>
            {l.company && <span className="text-sm text-portal-muted">· {l.company}</span>}
            {l.country && <span className="text-sm text-portal-muted">· {l.country}</span>}
            <span className="ml-auto text-xs text-portal-muted">
              {SOURCE_LABEL[l.source] ?? l.source} · {fmtIST(l.created_at)} IST · {l.owner_name ? `Owner: ${l.owner_name}` : 'Unassigned'}
            </span>
          </div>
          <div className="grid gap-1 text-sm text-slate-700 sm:grid-cols-4">
            {l.email && <a href={`mailto:${l.email}`} className="truncate underline">{l.email}</a>}
            {l.phone && <a href={`tel:${l.phone}`} className="underline">{l.phone}</a>}
            {(l.product_name || l.category_name) && <span>Interested in: {l.product_name || l.category_name}</span>}
            {l.quantity && <span>Qty: {l.quantity}</span>}
          </div>
          {l.message && <p className="text-sm text-slate-600">“{l.message}”</p>}
          {l.chat_summary && (
            <div className="rounded-lg bg-slate-50 p-3 text-sm">
              <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Koko chat summary</p>
              <p className="whitespace-pre-wrap">{l.chat_summary}</p>
            </div>
          )}
          {l.outcome && <p className="text-xs text-slate-500">Outcome: {l.outcome.replace(/_/g, ' ')}</p>}
          <button onClick={() => setOpen(open === l.id ? null : l.id)} className="text-xs font-semibold underline">
            {open === l.id ? 'Hide actions' : `Work on it${l.note_count ? ` · ${l.note_count} notes` : ''}`}
          </button>
          {open === l.id && <LeadActions lead={l} staff={staff} admin={admin} onDone={load} />}
        </div>
      ))}
      {more && <button onClick={() => setPages((n) => n + 1)} className="btn-ghost w-full">Load more (older leads)</button>}
    </div>
  );
}

function LeadActions({ lead, staff, admin, onDone }: { lead: Lead; staff: Colleague[]; admin: boolean; onDone: () => void }) {
  const outcomes = useOutcomes(); // the one list, from the server (plan C)
  const [notes, setNotes] = useState<LeadNote[]>([]);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [notesErr, setNotesErr] = useState<unknown>(null);

  const loadNotes = useCallback(() => {
    setNotesErr(null);
    api<LeadNote[]>(`/employee/leads/${lead.id}/notes`).then(setNotes).catch(setNotesErr);
  }, [lead.id]);
  useEffect(() => {
    loadNotes();
  }, [loadNotes]);

  /** Returns true when it worked, so the caller knows whether to clear what was typed. */
  async function run(fn: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setErr('');
    try {
      await fn();
      loadNotes();
      onDone();
      return true;
    } catch (e) {
      setErr(e instanceof ApiFailure ? e.message : 'Could not save.');
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function addNote(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form));
    // Clear the box only after a successful save: if it failed, what was typed stays to try again
    if (await run(() => api(`/employee/leads/${lead.id}/notes`, { method: 'POST', body: f }))) form.reset();
  }

  return (
    <div className="space-y-3 rounded-lg border border-slate-200 p-3">
      {notesErr != null && <LoadError error={notesErr} onRetry={loadNotes} />}
      {notes.length > 0 && (
        <ul className="space-y-1 text-sm">
          {notes.map((n) => (
            <li key={n.id}><span className="text-xs text-slate-400">{fmtIST(n.created_at)} · {n.user_name} · {n.kind}</span><br />{n.text}</li>
          ))}
        </ul>
      )}
      <form method="post" onSubmit={addNote} className="flex flex-wrap gap-2">
        <select name="kind" className="input w-auto"><option value="call">Call</option><option value="email">Email</option><option value="note">Note</option></select>
        <input name="text" required maxLength={2000} placeholder="What happened? e.g. Called, wants samples of 3-in-1" className="input min-w-[12rem] flex-1" />
        <button disabled={busy} className="btn-dark">Log</button>
      </form>
      <div className="flex flex-wrap items-center gap-2">
        {lead.status === 'new' && <button disabled={busy} onClick={() => run(() => api(`/employee/leads/${lead.id}`, { method: 'PATCH', body: { status: 'contacted' } }))} className="btn-ghost py-1 text-xs">Mark contacted</button>}
        {lead.status !== 'closed' && (
          <select
            disabled={busy}
            defaultValue=""
            onChange={(e) => e.target.value && run(() => api(`/employee/leads/${lead.id}`, { method: 'PATCH', body: { status: 'closed', outcome: e.target.value } }))}
            className="input w-auto py-1 text-base md:text-xs"
          >
            <option value="">Close with outcome…</option>
            {outcomes.filter((o) => o.key !== 'call_back').map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
          </select>
        )}
        {lead.status === 'closed' && <button disabled={busy} onClick={() => run(() => api(`/employee/leads/${lead.id}`, { method: 'PATCH', body: { status: 'contacted' } }))} className="btn-ghost py-1 text-xs">Reopen</button>}
        <select
          disabled={busy}
          defaultValue=""
          onChange={(e) => e.target.value && run(() => api(admin ? `/admin/leads/${lead.id}/assign` : `/employee/leads/${lead.id}/handover`, { method: 'POST', body: { user_id: Number(e.target.value) } }))}
          className="input w-auto py-1 text-base md:text-xs"
        >
          <option value="">{admin ? 'Assign to…' : 'Hand over to…'}</option>
          {staff.filter((c) => c.id !== lead.assigned_to).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </div>
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  );
}

/** The numbers above the list: open, new, due soon, overdue, closed (of the leads shown, filters included; "+"
 * when older leads are not loaded yet). */
function Summary({ leads, more }: { leads: Lead[]; more: boolean }) {
  const n = leadSummary(leads);
  const items: [string, number, string][] = [
    ['Open', n.open, 'text-portal-ink'], ['New', n.fresh, 'text-portal-ink'],
    ['Due soon', n.dueSoon, n.dueSoon ? 'text-amber-700' : 'text-portal-ink'],
    ['Overdue', n.overdue, n.overdue ? 'text-red-700' : 'text-portal-ink'], ['Closed', n.closed, 'text-portal-muted'],
  ];
  return (
    <section aria-label="Leads in this list">
    <dl className="grid grid-cols-3 gap-2 sm:grid-cols-5">
      {items.map(([label, value, tone]) => (
        <div key={label} className="rounded-xl border border-portal-line bg-portal-card px-3 py-2 shadow-portal">
          <dt className="text-xs text-portal-muted">{label}</dt>
          <dd className={`font-display text-xl font-extrabold tabular-nums ${tone}`}>{value}{more && value > 0 ? '+' : ''}</dd>
        </div>
      ))}
    </dl>
    </section>
  );
}

const RING_COLOUR = { ok: '#12b76a', due_soon: '#f79009', overdue: '#f04438', done: '#98a2b3' } as const;

/** How much of the lead's reply (or close) time is used, as a ring. Decoration: the label next to it says it in
 * words ("Respond in 12 min"), so screen readers skip it. */
function TimerRing({ lead }: { lead: Lead }) {
  const share = ringShare(lead, useNow(60_000)); // the ring moves on every minute
  if (share === null) return null;
  const r = 7, c = 2 * Math.PI * r;
  return (
    <svg aria-hidden viewBox="0 0 18 18" className="h-[18px] w-[18px] shrink-0 -rotate-90">
      <circle cx="9" cy="9" r={r} fill="none" stroke="#eaecf0" strokeWidth="2.5" />
      {/* Nothing used yet: no coloured arc (a round end would draw a dot) */}
      {share >= 0.01 && <circle cx="9" cy="9" r={r} fill="none" stroke={RING_COLOUR[lead.sla_state]} strokeWidth="2.5" strokeLinecap="round"
        strokeDasharray={`${share * c} ${c}`} />}
    </svg>
  );
}
