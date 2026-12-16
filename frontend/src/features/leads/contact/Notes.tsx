'use client';
import { useEffect, useRef, useState } from 'react';
import { fmtIST, Msg } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { type Lead, type LeadNote } from '../api';

export default function Notes({ lead, notes, onChange }: { lead: Lead; notes: LeadNote[] | null; onChange: () => void }) {
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const formEl = useRef<HTMLFormElement>(null);
  const draft = useFormDraft(`lead-note-${lead.id}`, formEl); // a note typed and left: kept for draft_hours
  useEffect(() => box.current?.focus(), []); // opened from the quick action: ready to type
  async function add(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      await api(`/employee/leads/${lead.id}/notes`, { method: 'POST', body: Object.fromEntries(new FormData(form)) });
      draft.clear();
      form.reset();
      setMsg(null);
      onChange();
    } catch (err) {
      setMsg({ ok: false, text: errorText(err, 'Could not save the note.') });
    }
  }
  const shown = (notes ?? []).filter((n) => ['note', 'call', 'email'].includes(n.kind)).reverse();
  return (
    <div className="space-y-4">
      <form ref={formEl} method="post" onSubmit={add} className="space-y-2">
        <DraftNote draft={draft} />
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
