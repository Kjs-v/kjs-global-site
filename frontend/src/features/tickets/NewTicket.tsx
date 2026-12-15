'use client';
// New ticket: title, description, severity, type, project (and sub project), and none, one or more assignees.
// Without assignees the ticket waits in the queue (auto-assign picks someone later, if the super admin turned it on).
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, type Colleague } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { Button } from '@/shared/ui/ui';
import PersonPicker from '@/shared/ui/PersonPicker';
import { errorText } from '@/shared/ui/LoadError';
import { useDraft } from '@/shared/lib/useDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { countWords, word, type Ticket, type TicketSettings } from './tickets';

export default function NewTicket({ settings, people, parentId, start, onDone, onClose }: {
  settings: TicketSettings; people: Colleague[]; parentId?: number; onDone: (t: Ticket) => void; onClose: () => void;
  start?: { title: string; description: string }; // filled in to begin with (a lead's Task tab names the lead)
}) {
  const lim = useMe().limits;
  const minTitle = lim?.ticket_min_title_words ?? 3;
  const minDesc = lim?.ticket_min_description_words ?? 5;
  const w = (x: string) => word(settings, x);
  const [f, setF] = useState({
    title: start?.title ?? '', description: start?.description ?? '', severity: settings.severities.at(-2)?.key ?? settings.severities[0]?.key ?? '',
    kind: settings.types[0]?.key ?? '', project: settings.projects[0]?.key ?? '', sub_project: '',
  });
  const [who, setWho] = useState<number[]>([]);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  // What was typed is kept for draft_hours: one draft for a ticket, one for each parent's sub-ticket, one for each
  // lead's task (start). Sent or cancelled: gone.
  const typedNow = useMemo(() => ({ ...f, who }), [f, who]);
  const draft = useDraft(`new-ticket${parentId ? `-under-${parentId}` : ''}${start ? `-for-${start.title}` : ''}`, typedNow, ({ who: w2, ...rest }) => { setF(rest); setWho(w2); });
  const close = () => { draft.clear(); onClose(); };
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => first.current?.focus(), []);
  const subs = settings.projects.find((p) => p.key === f.project)?.subs ?? [];
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value, ...(k === 'project' ? { sub_project: '' } : {}) });

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (countWords(f.title) < minTitle) return setErr(`Write at least ${minTitle} words in the title.`);
    if (countWords(f.description) < minDesc) return setErr(`Write at least ${minDesc} words in the description.`);
    setBusy(true);
    setErr('');
    try {
      const t = await api<Ticket>('/tickets', { method: 'POST', body: { ...f, sub_project: f.sub_project || null, assignee_ids: who, parent_id: parentId ?? null } });
      draft.clear();
      onDone(t);
    } catch (e2) {
      setErr(errorText(e2, 'Could not raise the ticket. Check your connection and try again.')); // the form keeps what was typed
    } finally {
      setBusy(false);
    }
  }

  const pick = (label: string, k: keyof typeof f, opts: string[], blank?: string) => (
    <div>
      <label className="label" htmlFor={`nt-${k}`}>{w(label)}</label>
      <select id={`nt-${k}`} value={f[k]} onChange={set(k)} className="input">
        {blank !== undefined && <option value="">{blank}</option>}
        {opts.map((o) => <option key={o} value={o}>{w(o)}</option>)}
      </select>
    </div>
  );

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm" onKeyDown={(e) => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); if (!busy) close(); } }}>
      <form onSubmit={send} role="dialog" aria-modal="true" aria-labelledby="nt-title-h" className="max-h-[90dvh] w-full max-w-2xl space-y-3 overflow-y-auto rounded-xl bg-white shadow-xl">
        <div className="flex items-center justify-between rounded-t-xl bg-portal-navy px-5 py-3 text-white">
          <h2 id="nt-title-h" className="text-base font-semibold">{w(parentId ? 'New sub-ticket' : 'New ticket')}</h2>
          <button type="button" onClick={close} aria-label="Close" className="rounded px-2 text-lg hover:bg-white/10">✕</button>
        </div>
        <DraftNote draft={draft} className="mx-5" />
        <div className="grid gap-3 px-5 md:grid-cols-2">
          <div className="md:col-span-2">
            <label className="label" htmlFor="nt-title">{w('Title')}</label>
            <input id="nt-title" ref={first} value={f.title} onChange={set('title')} maxLength={200} className="input" placeholder="Printer on floor two is jammed" />
          </div>
          <div className="md:col-span-2">
            <label className="label" htmlFor="nt-description">{w('Description')}</label>
            <textarea id="nt-description" value={f.description} onChange={set('description')} rows={4} maxLength={lim?.ticket_body_max ?? 5000} className="input" />
          </div>
          {pick('Severity', 'severity', settings.severities.map((s) => s.key))}
          {pick('Type', 'kind', settings.types.map((s) => s.key))}
          {pick('Project', 'project', settings.projects.map((s) => s.key))}
          {subs.length > 0 ? pick('Sub project', 'sub_project', subs, '—') : <div />}
          <div className="md:col-span-2">
            <label className="label" htmlFor="nt-who">{w('Assignees')}</label>
            <div className="mb-2 flex flex-wrap gap-1.5">
              {who.length === 0 && <span className="text-xs text-slate-500">None yet: it waits in the queue.</span>}
              {who.map((id) => (
                <span key={id} className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs">
                  {people.find((p) => p.id === id)?.name ?? `#${id}`}
                  <button type="button" aria-label="Remove" onClick={() => setWho(who.filter((x) => x !== id))} className="text-slate-500 hover:text-red-700">✕</button>
                </span>
              ))}
            </div>
            <PersonPicker id="nt-who" people={people.filter((p) => !who.includes(p.id))} value="" emptyLabel="Add a person…"
              onChange={(id) => id && setWho([...who, Number(id)])} />
          </div>
        </div>
        {err && <p role="alert" className="px-5 text-sm text-red-700">{err}</p>}
        <div className="flex justify-end gap-2 border-t border-slate-100 px-5 py-3">
          <Button onClick={close} disabled={busy}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy}>{busy ? 'Raising…' : w('Raise ticket')}</Button>
        </div>
      </form>
    </div>
  );
}
