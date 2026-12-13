'use client';
// Lead Management > Contacts > one contact. Opens on one enquiry (the lead in the address); the person's
// other enquiries are chips under the name. Same page for admin and staff.
// Left: the header, the lead pipeline (New → Contacted → Closed) and the tabs (Info, Notes, Task, Files,
// Timeline). Right: the work ticket (deadlines run there, 13 Dec) and quick actions (Notes, Tickets, Files, Move to).
import Link from 'next/link';
import { useOutcomes } from '@/features/leads/outcomes';
import { useParams } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';
import FileList from '@/shared/ui/FileList';
import { useMe } from '@/shared/lib/me';

import { canSee } from '@/shared/lib/modules';
import { Icon, type IconName } from '@/shared/ui/icons';
import { EmptyState, fmtIST, Msg, Pill } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { api, ApiFailure, type Colleague } from '@/shared/lib/api';
import NewTicket from '@/features/tickets/NewTicket';
import { type Ticket, type TicketSettings } from '@/features/tickets/tickets';
import { type ContactDetail, type Lead, type LeadNote, type LeadTicket } from '@/features/leads/api';

const SOURCE: Record<string, string> = {
  enquiry_form: 'Website enquiry', price_sheet: 'Price sheet', spec_pdf: 'Spec sheet', sample: 'Sample request',
  quote: 'Quote request', configurator: 'Private-label tool', koko: 'Koko chat', internal: 'Internal (added by staff)',
  website_offer: 'Website offer',
};
const STAGES = [
  { key: 'new', label: 'New', dot: 'bg-sky-500' },
  { key: 'contacted', label: 'Contacted', dot: 'bg-amber-500' },
  { key: 'closed', label: 'Closed', dot: 'bg-emerald-500' },
] as const;
type Tab = 'info' | 'notes' | 'task' | 'files' | 'timeline';
const TABS: { key: Tab; label: string; icon: IconName }[] = [
  { key: 'info', label: 'Info', icon: 'info' },
  { key: 'notes', label: 'Notes', icon: 'note' },
  { key: 'task', label: 'Tickets', icon: 'tasks' }, // tasks are tickets: deadlines and reminders run there
  { key: 'files', label: 'Files', icon: 'file' },
  { key: 'timeline', label: 'Timeline', icon: 'history' },
];

export default function ContactPage() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const [data, setData] = useState<ContactDetail | null>(null);
  const [failed, setFailed] = useState('');
  const [tab, setTab] = useState<Tab>('info');
  const [sharing, setSharing] = useState(false);
  const [notes, setNotes] = useState<LeadNote[] | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null); // any other failure: shown with "Try again"

  const load = useCallback(() => {
    setLoadErr(null);
    api<ContactDetail>(`/employee/contacts/${id}`)
      .then((d) => { setData(d); setFailed(''); })
      .catch((e) => {
        if (e instanceof ApiFailure && e.status === 404) setFailed('This lead was not found, or it belongs to a colleague.');
        else setLoadErr(e);
      });
    api<LeadNote[]>(`/employee/leads/${id}/notes`).then(setNotes).catch((e) => { setNotes([]); setLoadErr(e); });
  }, [id]);
  useEffect(() => {
    load();
  }, [load]);

  if (failed) return <div className="space-y-4"><Back name="" /><EmptyState title="Can't open this contact" text={failed} /></div>;
  if (!data) return loadErr ? <div className="space-y-4"><Back name="" /><LoadError error={loadErr} onRetry={load} /></div> : <Loading />;
  const lead = data.lead;
  const canWriteFiles = lead.assigned_to === me.id || me.permissions.includes('leads.view_all');

  return (
    <div className="space-y-4">
      <Back name={lead.name} />
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0 space-y-4">
          <Header lead={lead} enquiries={data.enquiries} />
          <Pipeline lead={lead} onChange={load} />
          <div className="card">
            <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-slate-100 px-3 pt-2">
              {TABS.map((t) => (
                <button key={t.key} role="tab" aria-selected={tab === t.key} type="button" onClick={() => setTab(t.key)}
                  className={`flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2 text-sm ${tab === t.key ? 'border-orange-500 font-semibold text-orange-600' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>
                  <Icon name={t.icon} className="h-4 w-4" />{t.label}
                </button>
              ))}
            </div>
            <div className="p-4">
              {tab === 'info' && <Info lead={lead} />}
              {tab === 'notes' && <Notes lead={lead} notes={notes} onChange={load} />}
              {tab === 'task' && <Tasks lead={lead} />}
              {/* Same rule as the server: an unassigned lead's files can be seen, but only its owner
                  (or leads.view_all) adds files or asks to delete them */}
              {tab === 'files' && <FileList ownerType="lead" ownerId={String(lead.id)}
                canUpload={canWriteFiles} canRequestDelete={canWriteFiles} />}
              {tab === 'timeline' && <Timeline lead={lead} notes={notes} />}
            </div>
          </div>
        </div>

        <aside className="space-y-4">
          <TicketCard tickets={data.tickets ?? []} />
          <div className="card p-4">
            <h2 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-500">Quick actions</h2>
            <div className="grid grid-cols-2 gap-2">
              <Quick icon="note" label="Notes" onClick={() => setTab('notes')} />
              <Quick icon="tasks" label="Tickets" onClick={() => setTab('task')} />
              <Quick icon="file" label="Files" onClick={() => setTab('files')} wide />
              <Quick icon="share" label="Move to…" onClick={() => setSharing(!sharing)} wide />
            </div>
            {sharing && <Share lead={lead} onDone={() => { setSharing(false); load(); }} />}
          </div>
        </aside>
      </div>
    </div>
  );
}

/** The enquiry's work ticket (given from the Leads page, or its buyer's new enquiry): who has it, open or done. */
function TicketCard({ tickets }: { tickets: LeadTicket[] }) {
  const t = tickets[0];
  return (
    <div className="card space-y-3 p-4">
      <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">Ticket</h2>
      {t ? (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{t.label}</span>
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${t.open ? 'bg-indigo-100 text-indigo-800' : 'bg-slate-100 text-slate-700'}`}>{t.open ? 'Open' : 'Done'}</span>
            {t.with && <span className="ml-auto text-sm text-slate-600">with {t.with}</span>}
          </div>
          <p className="text-sm text-slate-600">Deadlines and reminders run on the ticket. It closes by itself when nothing in it is open any more.</p>
          <Link href={`/employee/tasks?ticket=${t.id}`} className="btn-ghost block text-center">Open ticket</Link>
        </>
      ) : (
        <p className="text-sm text-slate-600">No ticket yet. One is raised when this lead is given out from Leads. Tickets you raise yourself are in the Tickets tab.</p>
      )}
    </div>
  );
}

function Back({ name }: { name: string }) {
  return (
    <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-lg font-semibold">
      <Link href="/employee/leads" aria-label="Back to Leads" className="rounded p-1 text-slate-500 hover:bg-slate-100"><Icon name="arrow" className="h-5 w-5" /></Link>
      <span className="text-slate-300">|</span>
      <Link href="/employee/leads" className="hover:underline">Leads</Link>
      {name && <><span className="text-slate-400">›</span><span>{name}</span></>}
    </nav>
  );
}

// The phone is hidden until asked for (the screen may be seen by others); the last 4 digits help recognise it
const maskPhone = (phone: string) => `${'*'.repeat(8)}${phone.replace(/\D/g, '').slice(-4)}`;

/** The Info tab's phone: masked like the header's until clicked (it showed the full number at once). */
function InfoPhone({ phone }: { phone: string }) {
  const [show, setShow] = useState(false);
  if (!phone) return null;
  return show ? <a href={`tel:${phone.replace(/\s/g, '')}`} className="hover:underline">{phone}</a>
    : <button type="button" onClick={() => setShow(true)} title="Show the number" aria-label={`Show the phone number ending ${phone.replace(/\D/g, '').slice(-4)}`} className="hover:underline">{maskPhone(phone)}</button>;
}

function Header({ lead, enquiries }: { lead: Lead; enquiries: Lead[] }) {
  const [showPhone, setShowPhone] = useState(false);
  const masked = lead.phone ? maskPhone(lead.phone) : '';
  return (
    <div className="card flex flex-wrap items-start gap-4 p-4">
      <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-orange-50 text-xl font-bold text-orange-600">
        {lead.name.charAt(0).toUpperCase()}
      </span>
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-xl font-semibold">{lead.name}</h1>
          <Pill value={lead.status} />
          {lead.company && <span className="text-sm text-slate-500">· {lead.company}</span>}
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          {lead.email && <a href={`mailto:${lead.email}`} className="max-w-full rounded-full bg-slate-100 px-3 py-1 [overflow-wrap:anywhere] hover:bg-slate-200">{lead.email}</a>}
          {lead.phone && (
            showPhone ? <a href={`tel:${lead.phone.replace(/\s/g, '')}`} className="rounded-full bg-slate-100 px-3 py-1 hover:bg-slate-200">{lead.phone}</a>
              : <button type="button" onClick={() => setShowPhone(true)} title="Show the number" className="rounded-full bg-slate-100 px-3 py-1 hover:bg-slate-200">{masked}</button>
          )}
        </div>
        {enquiries.length > 1 && (
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-slate-500">{enquiries.length} enquiries:</span>
            {enquiries.map((e) => (
              <Link key={e.id} href={`/employee/contacts/${e.id}`} aria-current={e.id === lead.id ? 'page' : undefined}
                className={`rounded-full px-2.5 py-0.5 ring-1 ${e.id === lead.id ? 'bg-orange-50 font-semibold text-orange-700 ring-orange-200' : 'text-slate-600 ring-slate-200 hover:bg-slate-50'}`}>
                {e.product_name || e.category_name || SOURCE[e.source] || e.source} · {fmtIST(e.created_at)}
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function ago(iso: string) {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 60) return `${mins} minute${mins === 1 ? '' : 's'}`;
  const h = Math.round(mins / 60);
  if (h < 48) return `${h} hour${h === 1 ? '' : 's'}`;
  return `${Math.round(h / 24)} days`;
}

function Pipeline({ lead, onChange }: { lead: Lead; onChange: () => void }) {
  const outcomes = useOutcomes(); // the one list, from the server (plan C)
  const [closing, setClosing] = useState(false);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  async function move(status: string, outcome = '') {
    setBusy(true);
    setErr('');
    try {
      await api(`/employee/leads/${lead.id}`, { method: 'PATCH', body: { status, outcome } });
      setClosing(false);
      onChange();
    } catch (e) {
      setErr(e instanceof ApiFailure ? e.message : 'Could not change the stage.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="card space-y-3 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="font-semibold">Lead Pipeline</h2>
          <p className="text-xs text-slate-500">Track movement across the sales funnel</p>
        </div>
        <div className="flex flex-wrap gap-2 text-xs text-slate-600">
          <span className="rounded-md border border-slate-200 px-2 py-1">Received {fmtIST(lead.created_at)}</span>
          <span className="rounded-md border border-slate-200 px-2 py-1">{ago(lead.created_at)} ago</span>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {STAGES.map((s) => {
          const here = lead.status === s.key;
          return (
            <button key={s.key} type="button" disabled={busy || here}
              onClick={() => (s.key === 'closed' ? setClosing(true) : move(s.key))}
              aria-pressed={here}
              className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm ${here ? 'bg-blue-600 font-semibold text-white' : 'bg-slate-50 text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'}`}>
              <span className={`h-2 w-2 rounded-full ${here ? 'bg-white' : s.dot}`} />{s.label}
            </button>
          );
        })}
        {closing && (
          <select autoFocus disabled={busy} defaultValue="" onChange={(e) => e.target.value && move('closed', e.target.value)} className="input w-auto py-1 text-base md:text-sm">
            <option value="">Close with outcome…</option>
            {outcomes.filter((o) => o.key !== 'call_back').map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
          </select>
        )}
      </div>
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  );
}

function Field({ icon, label, children }: { icon: IconName; label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 gap-3">{/* min-w-0: a long email wraps instead of widening the page (XB-25) */}
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-orange-50 text-orange-500"><Icon name={icon} className="h-4 w-4" /></span>
      <div className="min-w-0">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        <p className="text-sm text-slate-800 [overflow-wrap:anywhere]">{children || '—'}</p>
      </div>
    </div>
  );
}

function Info({ lead }: { lead: Lead }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 rounded-lg border border-slate-100 p-4 sm:grid-cols-2 lg:grid-cols-3">
        <Field icon="check" label="Lead status">{lead.status === 'closed' ? `Closed${lead.outcome ? ` (${lead.outcome.replace(/_/g, ' ')})` : ''}` : 'Active'}</Field>
        <Field icon="mail" label="Email">{lead.email}</Field>
        <Field icon="phone" label="Phone">{lead.phone ? <InfoPhone phone={lead.phone} /> : null}</Field>
        <Field icon="box" label="Product">{lead.product_name}</Field>
        <Field icon="globe" label="Source">{SOURCE[lead.source] ?? lead.source}</Field>
        <Field icon="layers" label="Category">{lead.category_name}</Field>
        <Field icon="user" label="Owner">{lead.owner_name ?? 'Unassigned'}</Field>
        <Field icon="user" label="Created by">{lead.created_by_name ?? (lead.source === 'internal' ? '' : 'Website visitor')}</Field>
        <Field icon="clock" label="Created at">{fmtIST(lead.created_at)}</Field>
        <Field icon="clock" label="Updated at">{lead.updated_at ? fmtIST(lead.updated_at) : ''}</Field>
        <Field icon="home" label="Company">{lead.company}</Field>
        <Field icon="globe" label="Country">{lead.country}</Field>
        <Field icon="users" label="Buyer type">{lead.buyer_type}</Field>
        <Field icon="box" label="Quantity">{lead.quantity}</Field>
      </div>
      {lead.extra && Object.keys(lead.extra).length > 0 && (
        <div className="rounded-lg border border-slate-100 p-4 text-sm">
          <p className="mb-2 text-xs font-semibold uppercase text-slate-500">Extra Info</p>
          <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[max-content_1fr]">
            {Object.entries(lead.extra).map(([k, val]) => (
              <div key={k} className="contents"><dt className="text-slate-500">{k}</dt><dd className="break-words">{val}</dd></div>
            ))}
          </dl>
        </div>
      )}
      {lead.message && (
        <div className="rounded-lg bg-slate-50 p-3 text-sm">
          <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Message</p>
          <p className="whitespace-pre-wrap">{lead.message}</p>
        </div>
      )}
      {lead.chat_summary && (
        <div className="rounded-lg bg-slate-50 p-3 text-sm">
          <p className="mb-1 text-xs font-semibold uppercase text-slate-500">Koko chat summary</p>
          <p className="whitespace-pre-wrap">{lead.chat_summary}</p>
        </div>
      )}
    </div>
  );
}

function Notes({ lead, notes, onChange }: { lead: Lead; notes: LeadNote[] | null; onChange: () => void }) {
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  useEffect(() => box.current?.focus(), []); // opened from the quick action: ready to type
  async function add(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      await api(`/employee/leads/${lead.id}/notes`, { method: 'POST', body: Object.fromEntries(new FormData(form)) });
      form.reset();
      setMsg(null);
      onChange();
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiFailure ? err.message : 'Could not save the note.' });
    }
  }
  const shown = (notes ?? []).filter((n) => ['note', 'call', 'email'].includes(n.kind)).reverse();
  return (
    <div className="space-y-4">
      <form method="post" onSubmit={add} className="space-y-2">
        <textarea ref={box} name="text" required maxLength={2000} rows={3} placeholder="What happened? e.g. Called, wants samples of 3-in-1" className="input" />
        <div className="flex items-center gap-2">
          {/* A call or email also counts as the first reply (stops the respond timer) */}
          <select name="kind" className="input w-auto py-1"><option value="note">Note</option><option value="call">Call</option><option value="email">Email</option></select>
          <button className="btn-dark py-1">Add note</button>
        </div>
        <Msg msg={msg} />
      </form>
      {notes === null ? <Loading /> : shown.length === 0 ? <p className="text-sm text-slate-500">No notes yet.</p> : (
        <ul className="space-y-2">
          {shown.map((n) => (
            <li key={n.id} className="rounded-lg border border-slate-100 p-3 text-sm">
              <p className="mb-1 text-xs text-slate-400">{fmtIST(n.created_at)} · {n.user_name} · {n.kind}</p>
              <p className="whitespace-pre-wrap">{n.text}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// The Task tab raises a ticket about this lead (tasks became tickets: Tasks & Track). Old lead tasks are not shown.
function Tasks({ lead }: { lead: Lead }) {
  const [ready, setReady] = useState<{ settings: TicketSettings; people: Colleague[] } | null>(null);
  const [open, setOpen] = useState(false);
  const [made, setMade] = useState<Ticket | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const start = useCallback(() => {
    setLoadErr(null);
    Promise.all([api<TicketSettings>('/tickets/settings'), api<Colleague[]>('/employee/colleagues')])
      .then(([settings, people]) => { setReady({ settings, people }); setOpen(true); })
      .catch(setLoadErr);
  }, []);
  // Only the lead's number in the ticket: leads are private to their owner, tickets are seen by everyone
  const ticketsOn = canSee(useMe(), 'tickets');
  if (!ticketsOn) return <p className="text-sm text-slate-500">Tasks are tickets now, and tickets are switched off for you.</p>;
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">A job for this lead is a ticket in <Link href="/employee/tasks" className="font-medium text-orange-700 underline">Tasks &amp; Track</Link>: give it to someone, set its severity and follow it there.</p>
      <button type="button" className="btn-dark" onClick={start}>Raise a ticket for this lead</button>
      {loadErr ? <LoadError error={loadErr} onRetry={start} /> : null}
      {made && (
        <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">
          Ticket <Link href={`/employee/tasks?ticket=${made.id}`} className="font-semibold underline">{made.label}</Link> raised.
        </p>
      )}
      {open && ready && (
        <NewTicket settings={ready.settings} people={ready.people} onClose={() => setOpen(false)}
          start={{ title: `Follow up lead #${lead.id}`, description: `About lead #${lead.id} (open it from Leads). ` }}
          onDone={(t) => { setMade(t); setOpen(false); }} />
      )}
    </div>
  );
}

function Timeline({ lead, notes }: { lead: Lead; notes: LeadNote[] | null }) {
  const events = [
    { at: lead.created_at, title: `Lead received · ${SOURCE[lead.source] ?? lead.source}`, text: lead.created_by_name ? `Added by ${lead.created_by_name}` : '' },
    ...(lead.responded_at ? [{ at: lead.responded_at, title: 'First reply', text: '' }] : []),
    ...(lead.resolved_at ? [{ at: lead.resolved_at, title: 'Closed', text: lead.outcome.replace(/_/g, ' ') }] : []),
    ...(notes ?? []).map((n) => ({ at: n.created_at, title: `${n.kind === 'handover' ? 'Lead shared' : n.kind} · ${n.user_name}`, text: n.text })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <ol className="relative space-y-4 border-l border-slate-200 pl-5">
      {events.map((e, i) => (
        <li key={i} className="relative">
          <span className="absolute -left-[26px] top-1 h-3 w-3 rounded-full border-2 border-white bg-orange-500" />
          <p className="text-sm font-medium capitalize">{e.title}</p>
          <p className="text-xs text-slate-400">{fmtIST(e.at)}</p>
          {e.text && <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{e.text}</p>}
        </li>
      ))}
    </ol>
  );
}

function Quick({ icon, label, onClick, wide }: { icon: IconName; label: string; onClick: () => void; wide?: boolean }) {
  return (
    <button type="button" onClick={onClick} className={`flex flex-col items-center gap-1 rounded-lg border border-slate-200 p-3 text-sm text-slate-700 hover:border-orange-300 hover:bg-orange-50 ${wide ? 'col-span-2' : ''}`}>
      <Icon name={icon} className="h-5 w-5 text-emerald-600" />{label}
    </button>
  );
}

/** Lead Share: hand the lead to a colleague (admins and leads.view_all: assign it to anyone). */
function Share({ lead, onDone }: { lead: Lead; onDone: () => void }) {
  const me = useMe();
  const all = me.permissions.includes('leads.view_all');
  const [staff, setStaff] = useState<Colleague[]>([]);
  const [err, setErr] = useState('');
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const loadStaff = useCallback(() => {
    setLoadErr(null);
    api<Colleague[]>('/employee/colleagues').then(setStaff).catch(setLoadErr);
  }, []);
  useEffect(() => {
    loadStaff();
  }, [loadStaff]);
  async function give(userId: string) {
    if (!userId) return;
    try {
      await api(all ? `/admin/leads/${lead.id}/assign` : `/employee/leads/${lead.id}/handover`, { method: 'POST', body: { user_id: Number(userId) } });
      onDone();
    } catch (e) {
      setErr(e instanceof ApiFailure ? e.message : 'Could not share the lead.');
    }
  }
  return (
    <div className="mt-3 space-y-2">
      <label className="label" htmlFor="share-to">Share with</label>
      <select id="share-to" defaultValue="" onChange={(e) => give(e.target.value)} className="input">
        <option value="">{loadErr ? 'Could not load the list' : 'Pick a colleague…'}</option>
        {staff.filter((c) => c.id !== lead.assigned_to).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
      {loadErr != null && <LoadError error={loadErr} onRetry={loadStaff} />}
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  );
}
