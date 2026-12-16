'use client';
// A ticket's comments. No reason asked. Type @ and a name to mention someone: they get a bell and an email.
// Only the author edits or removes their comment.
import { useEffect, useMemo, useRef, useState } from 'react';
import { api, type Colleague } from '@/shared/lib/api';
import { useLoad } from '@/shared/lib/use-load';
import { useMe } from '@/shared/lib/me';
import { matchPeople } from '@/shared/lib/people';
import { Button, fmtIST } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import { useDraft } from '@/shared/lib/useDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { keptMentions, mentionAt, type PersonRef, type TicketComment } from './tickets';

export default function Comments({ ticketId, people, w, onChanged, onSeen }: {
  ticketId: number; people: Colleague[]; w: (x: string) => string; onChanged: () => void;
  onSeen: (upto: number) => void; // the newest comment shown: those count as seen (the tab badge)
}) {
  const me = useMe();
  const max = me.limits?.ticket_body_max ?? 5000;
  const [text, setText] = useState('');
  const [picked, setPicked] = useState<PersonRef[]>([]);
  const [mention, setMention] = useState<{ start: number; query: string } | null>(null);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState<{ id: number; body: string } | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  // A comment typed and left: kept for draft_hours (with the people it mentions)
  const typedNow = useMemo(() => ({ text, picked }), [text, picked]);
  const draft = useDraft(`ticket-comment-${ticketId}`, typedNow, (v) => { setText(v.text); setPicked(v.picked); });

  const { data: list, error: loadErr, load } = useLoad<TicketComment[]>(`/tickets/${ticketId}/comments`);

  useEffect(() => {
    const top = Math.max(0, ...(list ?? []).map((c) => c.id));
    if (top) onSeen(top);
  }, [list, onSeen]);

  const matches = mention ? matchPeople(people, mention.query, 6) : [];

  function typed(e: React.ChangeEvent<HTMLTextAreaElement>) {
    setText(e.target.value);
    setMention(mentionAt(e.target.value, e.target.selectionStart ?? e.target.value.length));
  }

  function pick(p: Colleague) {
    if (!mention) return;
    const end = mention.start + 1 + mention.query.length;
    const next = `${text.slice(0, mention.start)}@${p.name} ${text.slice(end)}`;
    setText(next);
    setPicked((old) => (old.some((x) => x.id === p.id) ? old : [...old, { id: p.id, name: p.name }]));
    setMention(null);
    requestAnimationFrame(() => box.current?.focus());
  }

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return setErr('Write something first.');
    setBusy(true);
    setErr('');
    try {
      await api(`/tickets/${ticketId}/comments`, { method: 'POST', body: { body: text, mention_ids: keptMentions(text, picked) } });
      draft.clear();
      setText('');
      setPicked([]);
      load();
      onChanged();
    } catch (e2) {
      setErr(errorText(e2, 'Could not send. Check your connection and try again.')); // the text stays
    } finally {
      setBusy(false);
    }
  }

  async function saveEdit() {
    if (!editing) return;
    try {
      await api(`/tickets/${ticketId}/comments/${editing.id}`, { method: 'PATCH', body: { body: editing.body } });
      setEditing(null);
      load();
    } catch (e2) {
      setErr(errorText(e2, 'Could not save.'));
    }
  }

  async function remove(id: number) {
    try {
      await api(`/tickets/${ticketId}/comments/${id}`, { method: 'DELETE' });
      load();
      onChanged(); // the count on the Comments tab goes down too
    } catch (e2) {
      setErr(errorText(e2, 'Could not remove.'));
    }
  }

  return (
    <div className="space-y-4">
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      {list === null && loadErr == null && <Loading />}
      {list?.length === 0 && <p className="text-sm text-slate-500">{w('No comments yet.')}</p>}
      <ol className="space-y-3">
        {list?.map((c) => (
          <li key={c.id} className="rounded-lg border border-slate-200 p-3">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <b className="text-portal-ink">{c.author?.name || '—'}</b>
              <span>{fmtIST(c.created_at)}{c.edited ? ' · edited' : ''}</span>
              {c.author?.id === me.id && editing?.id !== c.id && (
                <span className="ml-auto flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => setEditing({ id: c.id, body: c.body })}>Edit</Button>
                  <Button size="sm" variant="danger" onClick={() => remove(c.id)}>Remove</Button>
                </span>
              )}
            </div>
            {editing?.id === c.id ? (
              <div className="mt-2 space-y-2">
                <textarea aria-label="Edit comment" value={editing.body}
                  onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); setEditing(null); } }} maxLength={max} rows={3} onChange={(e) => setEditing({ ...editing, body: e.target.value })} className="input" />
                <div className="flex gap-2"><Button size="sm" variant="primary" onClick={saveEdit}>Save</Button><Button size="sm" onClick={() => setEditing(null)}>Cancel</Button></div>
              </div>
            ) : <p className="mt-1 whitespace-pre-wrap text-sm text-portal-ink">{c.body}</p>}
          </li>
        ))}
      </ol>
      <form onSubmit={send} className="relative space-y-2">
        <DraftNote draft={draft} />
        <label className="label" htmlFor="tc-new">{w('Add a comment')}</label>
        <textarea id="tc-new" ref={box} value={text} onChange={typed} rows={3} maxLength={max} className="input"
          placeholder="Type @ to mention someone" aria-autocomplete="list" aria-controls="tc-mentions"
          onKeyDown={(e) => { if (e.key === 'Escape' && mention) { e.preventDefault(); setMention(null); } }} />
        {mention && matches.length > 0 && (
          <ul id="tc-mentions" role="listbox" className="absolute z-10 w-64 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
            {matches.map((p) => (
              <li key={p.id} role="option" aria-selected={false}>
                <button type="button" onMouseDown={(e) => { e.preventDefault(); pick(p); }} className="block w-full px-3 py-1.5 text-left text-sm hover:bg-slate-100">{p.name}</button>
              </li>
            ))}
          </ul>
        )}
        {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
        <div className="flex justify-end"><Button type="submit" variant="primary" disabled={busy}>{busy ? 'Sending…' : w('Comment')}</Button></div>
      </form>
    </div>
  );
}
