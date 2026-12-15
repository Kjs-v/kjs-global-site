'use client';
// "Why?": every change to a ticket asks for a reason, saved with the change in its Activity.
// Our own small dialog (never the browser's prompt, which blocks the page).
import { useEffect, useRef, useState } from 'react';
import { Button } from '@/shared/ui/ui';
import { useMe } from '@/shared/lib/me';
import { errorText } from '@/shared/ui/LoadError';
import { useDraft } from '@/shared/lib/useDraft';
import DraftNote from '@/shared/ui/DraftNote';

export default function ReasonDialog({ title, action, onSend, onClose, draftName }: {
  title: string; action: string; onSend: (reason: string) => Promise<void>; onClose: () => void;
  draftName?: string; // the reason typed is kept for draft_hours under this name (the ticket and the change)
}) {
  const max = useMe().limits?.ticket_reason_max ?? 500;
  const [reason, setReason] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const draft = useDraft(draftName ?? '', reason, setReason, { ready: !!draftName });
  const close = () => { draft.clear(); onClose(); };
  useEffect(() => box.current?.focus(), []);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!reason.trim()) return setErr('Write why you are making this change.');
    setBusy(true);
    setErr('');
    try {
      await onSend(reason.trim());
      close();
    } catch (e2) {
      setErr(errorText(e2, 'Could not save. Check your connection and try again.')); // what was typed stays
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm" onKeyDown={(e) => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); if (!busy) close(); } }}>
      <form onSubmit={send} role="dialog" aria-modal="true" aria-labelledby="reason-title" className="w-full max-w-md space-y-3 rounded-xl bg-white p-5 shadow-xl">
        <h2 id="reason-title" className="text-base font-semibold text-portal-ink">{title}</h2>
        <DraftNote draft={draft} />
        <label className="label" htmlFor="reason-box">Why?</label>
        <textarea id="reason-box" ref={box} value={reason} onChange={(e) => setReason(e.target.value)} rows={3} maxLength={max} className="input" placeholder="This shows in the ticket's Activity." />
        {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
        <div className="flex justify-end gap-2">
          <Button onClick={close} disabled={busy}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy}>{busy ? 'Saving…' : action}</Button>
        </div>
      </form>
    </div>
  );
}
