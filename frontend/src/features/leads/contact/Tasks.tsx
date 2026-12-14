'use client';
import Link from 'next/link';
import { useCallback, useState } from 'react';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import LoadError from '@/shared/ui/LoadError';
import { api, type Colleague } from '@/shared/lib/api';
import NewTicket from '@/features/tickets/NewTicket';
import { type Ticket, type TicketSettings } from '@/features/tickets/tickets';
import { type Lead } from '../api';

// The Task tab raises a ticket about this lead (tasks became tickets: Tasks & Track). Old lead tasks are not shown.
export default function Tasks({ lead }: { lead: Lead }) {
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
