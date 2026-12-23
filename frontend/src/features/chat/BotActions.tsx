'use client';
// Approve / Reject under a KJS Bot message about a request (B2; which ones: backend bot_service.ACTIONS). The buttons
// call the same API as the Approvals page, so the server checks the same permissions. Once decided (here or anywhere
// else) the message says so instead ("Approved by Asha", meta.done) and the buttons are gone.
import { useState } from 'react';
import { api, ApiFailure } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import type { ChatMessage } from './chat';
import { confirmText, decisionBody, decisionCall, reasonQuestion } from './bot';

export default function BotActions({ m, onChanged }: { m: ChatMessage; onChanged: (m: ChatMessage) => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const meta = m.meta;
  if (!meta) return null;
  if (meta.done) return <p className="text-xs italic text-slate-500">{meta.done}</p>;
  const action = meta.action;
  if (!action || !meta.link) return null; // not a request, or not one this person may open

  async function decide(approve: boolean) {
    if (!action) return;
    const ask = confirmText(action, approve);
    if (ask && !window.confirm(ask)) return; // one tap must never delete a file
    const why = reasonQuestion(action, approve);
    const reason = why ? window.prompt(why)?.trim() : '';
    if (reason === undefined) return; // Cancel: nothing is decided
    if (why && reason.length < 3) return setErr('Say why you are rejecting it.');
    setBusy(true);
    setErr('');
    const done = (text: string) => onChanged({ ...m, meta: { ...meta, done: text } });
    try {
      await api(decisionCall(action), { method: 'POST', body: decisionBody(action, approve, reason) });
      done(`${approve ? 'Approved' : 'Rejected'} by you`);
    } catch (e) {
      if (e instanceof ApiFailure && e.status === 409 && e.body.code !== 'old_page') done('Already decided');
      else setErr(errorText(e, 'Could not save the decision.'));
    }
    setBusy(false);
  }
  return (
    <div className="mt-1 flex items-center gap-2 text-xs">
      <button type="button" disabled={busy} onClick={() => decide(true)} className="btn-gold px-3 py-1">Approve</button>
      <button type="button" disabled={busy} onClick={() => decide(false)} className="btn-ghost px-3 py-1">Reject</button>
      {err && <span role="alert" className="text-red-600">{err}</span>}
    </div>
  );
}
