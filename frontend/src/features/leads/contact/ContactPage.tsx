'use client';
// Lead Management > Contacts > one contact. Opens on one enquiry (the lead in the address); the person's
// other enquiries are chips under the name. Same page for admin and staff.
// Left: the header, the lead pipeline (New → Contacted → Closed) and the tabs (Info, Notes, Task, Files,
// Timeline). Right: the work ticket (deadlines run there, 13 Dec) and quick actions (Notes, Tickets, Files, Move to).
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import FileList from '@/shared/ui/FileList';
import { useMe } from '@/shared/lib/me';
import { Icon, type IconName } from '@/shared/ui/icons';
import { EmptyState } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { api, ApiFailure } from '@/shared/lib/api';
import { type ContactDetail, type LeadNote, type LeadTicket } from '../api';
import Header from './Header';
import Pipeline from './Pipeline';
import Info from './Info';
import Notes from './Notes';
import Tasks from './Tasks';
import Timeline from './Timeline';
import Share from './Share';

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
      <Back name={lead.display_name} />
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

function Quick({ icon, label, onClick, wide }: { icon: IconName; label: string; onClick: () => void; wide?: boolean }) {
  return (
    <button type="button" onClick={onClick} className={`flex flex-col items-center gap-1 rounded-lg border border-slate-200 p-3 text-sm text-slate-700 hover:border-orange-300 hover:bg-orange-50 ${wide ? 'col-span-2' : ''}`}>
      <Icon name={icon} className="h-5 w-5 text-emerald-600" />{label}
    </button>
  );
}
