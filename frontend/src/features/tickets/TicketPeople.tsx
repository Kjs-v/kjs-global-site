// The ticket panel's people (17 Dec): one assignee at a time (or none), with Assign to me, Unassign and "give it
// to someone else", and the members (everyone linked to the ticket: past assignees, people added by hand, and the
// assignee). Every change goes through the panel's ask() ("Why?" first). Taking off the assignee from the members
// leaves the ticket unassigned (the server's rule).
import type { Colleague } from '@/shared/lib/api';
import { Button } from '@/shared/ui/ui';
import PersonPicker from '@/shared/ui/PersonPicker';
import { initials, type Ticket, type TicketChange } from './tickets';

const CROSS = <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>;

export default function TicketPeople({ t, people, meId, done, w, ask, onTake }: {
  t: Ticket; people: Colleague[]; meId: number; done: boolean; w: (x: string) => string;
  ask: (title: string, body: TicketChange, action?: string) => void; onTake: () => void;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 p-4">
      <h3 className="mb-3 text-[15px] font-semibold text-portal-ink">{w('Assignee')}</h3>
      {t.assignee ? (
        <div className="flex items-center gap-2.5">
          <span aria-hidden className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-[11px] font-bold text-slate-700">{initials(t.assignee.name)}</span>
          <span className="min-w-0 flex-1 truncate text-[15px] font-medium">{t.assignee.name}{t.assignee.id === meId && <span className="text-slate-500"> ({w('you')})</span>}</span>
          <Button size="sm" onClick={() => ask(`${w('Unassign')} ${t.assignee?.name ?? ''}`, { assignee_id: null }, w('Unassign'))}>{w('Unassign')}</Button>
        </div>
      ) : <p className="text-sm text-amber-700">{w('No one is working on this yet.')}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        <div className="min-w-[10rem] flex-1">
          <PersonPicker id="tp-assignee" people={people.filter((p) => p.id !== t.assignee?.id)} value=""
            emptyLabel={t.assignee ? `${w('Give it to someone else')}…` : `${w('Assign to')}…`}
            onChange={(v) => { const p = people.find((x) => String(x.id) === v); if (p) ask(`${w('Assign')} ${p.name}`, { assignee_id: p.id }, w('Assign')); }} />
        </div>
        {!done && t.assignee?.id !== meId && <Button onClick={onTake}>{w('Assign to me')}</Button>}
      </div>

      <h3 className="mb-2 mt-5 text-[15px] font-semibold text-portal-ink">{w('Members')}</h3>
      <div className="flex flex-col gap-2">
        {t.members.length === 0 && <p className="text-sm text-slate-500">{w('No members yet.')}</p>}
        {t.members.map((p) => (
          <div key={p.id} className="flex items-center gap-2.5">
            <span aria-hidden className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-[10px] font-bold text-slate-600">{initials(p.name)}</span>
            <span className="min-w-0 flex-1 truncate text-sm">{p.name}{p.id === meId && <span className="text-slate-500"> ({w('you')})</span>}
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
  );
}
