'use client';
// A ticket's sub-tickets. "New sub-ticket" raises a ticket with this one as its parent. The parent may be closed
// while sub-tickets are still open.
import { useCallback, useEffect, useState } from 'react';
import { api, type Colleague } from '@/shared/lib/api';
import { Button, Chip } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import NewTicket from './NewTicket';
import { isDone, type Ticket, type TicketSettings } from './tickets';

export default function SubTickets({ ticketId, settings, people, w, onOpen, onChanged, onDialog }: {
  ticketId: number; settings: TicketSettings; people: Colleague[]; w: (x: string) => string;
  onOpen: (id: number) => void; onChanged: () => void;
  onDialog: (open: boolean) => void; // the panel ignores Escape while the New sub-ticket form is open
}) {
  const [kids, setKids] = useState<Ticket[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [creating, setCreatingState] = useState(false);
  const setCreating = (v: boolean) => { setCreatingState(v); onDialog(v); };
  useEffect(() => () => onDialog(false), [onDialog]);
  const load = useCallback(() => {
    setErr(null);
    api<Ticket[]>(`/tickets/${ticketId}/children`).then(setKids).catch(setErr);
  }, [ticketId]);
  useEffect(load, [load]);
  const open = kids?.filter((k) => !isDone(settings, k.status)).length ?? 0;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-600">{kids ? `${kids.length} ${w('sub-tickets')}, ${open} ${w('open')}` : ''}</p>
        <Button variant="primary" size="sm" onClick={() => setCreating(true)}>+ {w('New sub-ticket')}</Button>
      </div>
      {err != null && <LoadError error={err} onRetry={load} />}
      {kids === null && err == null && <Loading />}
      {kids?.length === 0 && <p className="text-sm text-slate-500">{w('No sub-tickets yet.')}</p>}
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {kids?.map((k) => (
          <li key={k.id}>
            <button onClick={() => onOpen(k.id)} className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50">
              <span className="font-mono text-xs font-semibold">{k.label}</span>
              <span className="min-w-0 flex-1 truncate">{k.title}</span>
              <Chip tone={isDone(settings, k.status) ? 'ok' : 'plain'}>{w(k.status)}</Chip>
              <span className="text-xs text-slate-500">{k.assignees.map((p) => p.name).join(', ') || w('Unassigned')}</span>
            </button>
          </li>
        ))}
      </ul>
      {creating && (
        <NewTicket settings={settings} people={people} parentId={ticketId} onClose={() => setCreating(false)}
          onDone={() => { setCreating(false); load(); onChanged(); }} />
      )}
    </div>
  );
}
