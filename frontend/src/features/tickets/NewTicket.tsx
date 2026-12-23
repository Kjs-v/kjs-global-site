'use client';
// New ticket: title, description, severity, type, project (and sub project), one assignee (or none) and members.
// Without an assignee the ticket waits in the queue (auto-assign picks someone later, if the super admin turned it on).
// Files picked here upload once the ticket exists (they hang on its id); a failed file doesn't undo the ticket.
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, type Colleague } from '@/shared/lib/api';
import type { Guide } from '@/shared/lib/guide';
import { useMe } from '@/shared/lib/me';
import { Button } from '@/shared/ui/ui';
import { uploadFiles } from '@/shared/ui/FileList';
import { Icon } from '@/shared/ui/icons';
import PersonPicker from '@/shared/ui/PersonPicker';
import { errorText } from '@/shared/ui/LoadError';
import { useDraft } from '@/shared/lib/useDraft';
import DraftNote from '@/shared/ui/DraftNote';
import TicketGuide from './TicketGuide';
import { ticketSteps, type GuideField, type GuideStep } from './guideSteps';
import { countWords, word, type Ticket, type TicketSettings } from './tickets';

export default function NewTicket({ settings, people, parentId, start, guide, onDone, onClose }: {
  settings: TicketSettings; people: Colleague[]; parentId?: number; onDone: (t: Ticket) => void; onClose: () => void;
  start?: { title: string; description: string }; // filled in to begin with (a lead's Task tab names the lead)
  guide?: Guide; // KJS Bot's "Show me": the form fills itself in, step by step
}) {
  const lim = useMe().limits;
  const minTitle = lim?.ticket_min_title_words ?? 3;
  const minDesc = lim?.ticket_min_description_words ?? 5;
  const w = (x: string) => word(settings, x);
  const [f, setF] = useState({
    title: start?.title ?? '', description: start?.description ?? '', severity: settings.severities.at(-2)?.key ?? settings.severities[0]?.key ?? '',
    kind: settings.types[0]?.key ?? '', project: settings.projects[0]?.key ?? '', sub_project: '',
  });
  const [assignee, setAssignee] = useState<number | null>(null);
  const [who, setWho] = useState<number[]>([]); // the members (the assignee is added to them by the server)
  const [files, setFiles] = useState<File[]>([]);
  const filesOn = !settings.hidden_tabs.includes('Files'); // Files tab hidden: no picker (the server refuses them too)
  const [saved, setSaved] = useState<Ticket | null>(null); // raised, but a file failed: show which, then Done
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  // What was typed is kept for draft_hours: one draft for a ticket, one for each parent's sub-ticket, one for each
  // lead's task (start), one for each Show me (so it never mixes with something half typed). Sent or cancelled: gone.
  // done: Show me's fields that are filled in, or changed by the person. Kept too: opened again, it goes on from there
  const [done, setDone] = useState<string[]>([]);
  const typedNow = useMemo(() => ({ ...f, who, assignee, ...(guide ? { done } : {}) }), [f, who, assignee, guide, done]);
  // A draft from before one assignee has no "assignee": nobody is picked, its people stay as members
  const draft = useDraft(`new-ticket${parentId ? `-under-${parentId}` : ''}${start ? `-for-${start.title}` : ''}${guide ? `-shown-${guide.id}` : ''}`, typedNow,
    ({ who: w2, assignee: a2, done: d2, ...rest }) => { setF(rest); setDone(Array.isArray(d2) ? d2 : []); setWho(Array.isArray(w2) ? w2 : []); setAssignee(typeof a2 === 'number' ? a2 : null); });
  const close = () => { draft.clear(); onClose(); };
  const first = useRef<HTMLInputElement>(null);
  // Not while raising or uploading (a failed file must be shown); once raised, closing still shows the new ticket
  const quit = () => { if (busy) return; if (saved) onDone(saved); else close(); };
  useEffect(() => first.current?.focus(), []);
  const subs = settings.projects.find((p) => p.key === f.project)?.subs ?? [];
  const [steps] = useState(() => (guide ? ticketSteps(guide.values, settings, people) : []));
  const [showing, setShowing] = useState<GuideField | null>(steps[0]?.field ?? null); // Show me is at this field
  const mark = (k: string) => { if (guide) setDone((d) => (d.includes(k) ? d : [...d, k])); };
  // A sub project the person picked belongs to the project shown now: that one is theirs too
  const isDone = (k: string) => done.includes(k) || (k === 'project' && done.includes('sub_project'));
  function fill(s: GuideStep) {
    if (s.field === 'assignee') setAssignee(Number(s.value));
    else setF((old) => ({ ...old, [s.field]: String(s.value), ...(s.field === 'project' ? { sub_project: '' } : {}) }));
    mark(s.field);
  }
  const ring = (k: string) => (showing === k ? ' rounded-lg ring-2 ring-gold ring-offset-4' : '');
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
    mark(k);
    setF({ ...f, [k]: e.target.value, ...(k === 'project' ? { sub_project: '' } : {}) });
  };

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (saved) return onDone(saved);
    if (showing) return; // Enter while Show me is still filling in
    if (countWords(f.title) < minTitle) return setErr(`Write at least ${minTitle} words in the title.`);
    if (countWords(f.description) < minDesc) return setErr(`Write at least ${minDesc} words in the description.`);
    setBusy(true);
    setErr('');
    try {
      const t = await api<Ticket>('/tickets', { method: 'POST', body: { ...f, sub_project: f.sub_project || null, assignee_id: assignee, member_ids: who.filter((x) => x !== assignee), parent_id: parentId ?? null, bot_card: guide?.id ?? null } });
      draft.clear(); // the ticket exists now: its draft goes, even if a file fails below
      const failed = filesOn && files.length ? await uploadFiles('ticket', String(t.id), files) : [];
      if (failed.length) {
        setSaved(t);
        setErr(`${t.label} raised, but some files did not upload. ${failed.join(' ')} Add them from the ticket's Files tab.`);
        return;
      }
      onDone(t);
    } catch (e2) {
      setErr(errorText(e2, 'Could not raise the ticket. Check your connection and try again.')); // the form keeps what was typed
    } finally {
      setBusy(false);
    }
  }

  const pick = (label: string, k: keyof typeof f, opts: string[], blank?: string) => (
    <div className={ring(k)}>
      <label className="label" htmlFor={`nt-${k}`}>{w(label)}</label>
      <select id={`nt-${k}`} value={f[k]} onChange={set(k)} className="input">
        {blank !== undefined && <option value="">{blank}</option>}
        {opts.map((o) => <option key={o} value={o}>{w(o)}</option>)}
      </select>
    </div>
  );

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm" onKeyDown={(e) => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); if (!busy) quit(); } }}>
      <form onSubmit={send} role="dialog" aria-modal="true" aria-labelledby="nt-title-h" className="max-h-[90dvh] w-full max-w-2xl space-y-3 overflow-y-auto rounded-xl bg-white shadow-xl">
        <div className="flex items-center justify-between rounded-t-xl bg-portal-navy px-5 py-3 text-white">
          <h2 id="nt-title-h" className="text-base font-semibold">{w(parentId ? 'New sub-ticket' : 'New ticket')}</h2>
          <button type="button" onClick={quit} disabled={busy} aria-label="Close" className="rounded px-2 text-lg hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-50">✕</button>
        </div>
        {steps.length > 0 && <TicketGuide steps={steps} word={w} fill={fill} isDone={isDone} onAt={setShowing} />}
        <DraftNote draft={draft} className="mx-5" />
        <div className="grid grid-cols-1 gap-3 px-5 md:grid-cols-2">
          <div className={`md:col-span-2${ring('title')}`}>
            <label className="label" htmlFor="nt-title">{w('Title')}</label>
            <input id="nt-title" ref={first} value={f.title} onChange={set('title')} maxLength={200} className="input" placeholder="Printer on floor two is jammed" />
          </div>
          <div className={`md:col-span-2${ring('description')}`}>
            <label className="label" htmlFor="nt-description">{w('Description')}</label>
            <textarea id="nt-description" value={f.description} onChange={set('description')} rows={4} maxLength={lim?.ticket_body_max ?? 5000} className="input" />
          </div>
          {pick('Severity', 'severity', settings.severities.map((s) => s.key))}
          {pick('Type', 'kind', settings.types.map((s) => s.key))}
          {pick('Project', 'project', settings.projects.map((s) => s.key))}
          {subs.length > 0 ? pick('Sub project', 'sub_project', subs, '—') : <div />}
          <div className={`md:col-span-2${ring('assignee')}`}>
            <label className="label" htmlFor="nt-assignee">{w('Assignee')}</label>
            <div className="mb-2 flex flex-wrap gap-1.5">
              {assignee == null ? <span className="text-xs text-slate-500">None yet: it waits in the queue.</span> : (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800">
                  {people.find((p) => p.id === assignee)?.name ?? `#${assignee}`}
                  <button type="button" aria-label="Remove the assignee" onClick={() => { mark('assignee'); setAssignee(null); }} className="text-slate-500 hover:text-red-700">✕</button>
                </span>
              )}
            </div>
            <PersonPicker id="nt-assignee" people={people.filter((p) => p.id !== assignee)} value="" emptyLabel={assignee == null ? 'Pick a person…' : 'Pick someone else…'}
              onChange={(id) => { mark('assignee'); if (id) { setAssignee(Number(id)); setWho(who.filter((x) => x !== Number(id))); } }} />
          </div>
          <div className="md:col-span-2">
            <label className="label" htmlFor="nt-who">{w('Members')} <span className="font-normal text-slate-500">(optional)</span></label>
            <div className="mb-2 flex flex-wrap gap-1.5">
              {who.length === 0 && <span className="text-xs text-slate-500">Others linked to the ticket. They hear about comments and status changes.</span>}
              {who.map((id) => (
                <span key={id} className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs">
                  {people.find((p) => p.id === id)?.name ?? `#${id}`}
                  <button type="button" aria-label="Remove" onClick={() => setWho(who.filter((x) => x !== id))} className="text-slate-500 hover:text-red-700">✕</button>
                </span>
              ))}
            </div>
            <PersonPicker id="nt-who" people={people.filter((p) => !who.includes(p.id) && p.id !== assignee)} value="" emptyLabel="Add a member…"
              onChange={(id) => id && setWho([...who, Number(id)])} />
          </div>
          {filesOn && <div className="md:col-span-2">
            <span className="label">{w('Files')}</span>
            {/* The browser's own file button is hidden; this box opens it. Sent after the ticket is raised. */}
            <label htmlFor="nt-files" aria-disabled={saved != null}
              className="flex cursor-pointer items-center gap-3 rounded-lg border border-dashed border-slate-300 bg-white px-4 py-3 text-sm text-slate-500 hover:border-slate-400 hover:bg-slate-50 focus-within:ring-2 focus-within:ring-orange-300 aria-disabled:cursor-not-allowed aria-disabled:opacity-60">
              <Icon name="file" className="h-5 w-5 shrink-0 text-slate-400" />
              <span className="min-w-0 flex-1 truncate">
                {files.length ? files.map((x) => x.name).join(', ') : 'Add screenshots, documents…'}
              </span>
              <span className="shrink-0 rounded-md border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700">
                {files.length ? `${files.length} chosen · Change` : 'Choose files'}
              </span>
              <input id="nt-files" type="file" multiple className="sr-only" disabled={saved != null || busy}
                onChange={(e) => setFiles(Array.from(e.target.files ?? []))} />
            </label>
          </div>}
        </div>
        {err && <p role="alert" className="px-5 text-sm text-red-700">{err}</p>}
        <div className="flex justify-end gap-2 border-t border-slate-100 px-5 py-3">
          {!saved && <Button onClick={close} disabled={busy}>Cancel</Button>}
          <Button type="submit" variant="primary" disabled={busy || showing !== null}>{saved ? 'Done' : busy ? 'Raising…' : w('Raise ticket')}</Button>
        </div>
      </form>
    </div>
  );
}
