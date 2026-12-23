'use client';
// Confirm / Cancel under a KJS Bot card ("Raise this ticket?"). The message says what would be saved; nothing is saved
// before Confirm. The server keeps the card's state (backend bot_cards.py): a second click changes nothing.
import { useRouter } from 'next/navigation';
import { useRef, useState } from 'react';
import { api, SAVE_TIMEOUT_MS } from '@/shared/lib/api';
import { startGuide } from '@/shared/lib/guide';
import { okToLeave } from '@/shared/lib/leave-guard';
import { errorText } from '@/shared/ui/LoadError';
import type { ChatMessage } from './chat';

// "Show me": which form fills itself in, and its page
const GUIDES: Record<string, { form: string; page: string }> = { raise_ticket: { form: 'new-ticket', page: '/employee/tasks' } };

export default function BotCard({ m, onChanged }: { m: ChatMessage; onChanged: (m: ChatMessage) => void }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const sending = useRef(false); // `busy` shows only after the next draw: fast clicks would get past it
  const card = m.meta?.card;
  if (!card) return null;
  const guide = card.guided && card.action ? GUIDES[card.action] : undefined;
  // The form keeps what was typed (its draft), and the server takes one ticket from a card: opening it again is safe
  const openForm = () => {
    if (!guide || !okToLeave()) return; // something half filled on this page: the card keeps its "Open the form"
    startGuide({ form: guide.form, id: m.id, values: card.values ?? {} });
    router.push(guide.page);
  };
  if (card.state !== 'pending') {
    const bad = card.state === 'failed' || card.state === 'unsure';
    return (
      <div className="text-xs">
        <p role="status" className={`font-semibold ${bad ? 'text-red-700' : card.state === 'done' ? 'text-forest' : 'text-slate-500'}`}>{card.note}</p>
        {card.state === 'shown' && guide && <button type="button" onClick={openForm} className="font-semibold text-forest underline">Open the form</button>}
      </div>
    );
  }

  const showFirst = guide && card.prefer === 'show'; // the way this person likes it comes first

  async function decide(confirm: boolean, show = false) {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setErr('');
    try {
      const now = await api<ChatMessage>(`/chat/bot/cards/${m.id}`, { method: 'POST', body: { confirm, show }, safeToRepeat: true /* the server saves a card once */, timeoutMs: SAVE_TIMEOUT_MS });
      onChanged(now);
      if (show && now.meta?.card?.state === 'shown') openForm();
    } catch (e) {
      setErr(`${errorText(e, 'No answer.')} You can press again: it is never saved twice.`);
    }
    sending.current = false;
    setBusy(false);
  }
  return (
    <div className="mt-1 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={busy} onClick={() => decide(true)} className={`${showFirst ? 'btn-ghost order-1' : 'btn-gold'} px-3 py-1`}>{busy ? 'Saving…' : 'Confirm'}</button>
        <button type="button" disabled={busy} onClick={() => decide(false)} className={`btn-ghost px-3 py-1${showFirst ? ' order-2' : ''}`}>Cancel</button>
        {guide && <button type="button" disabled={busy} onClick={() => decide(false, true)} title="Opens the real form and fills it in step by step" className={`${showFirst ? 'btn-gold' : 'btn-ghost'} px-3 py-1`}>Show me</button>}
        <span className="order-3 text-slate-500">Or type what to change.</span>
      </div>
      {err && <p role="alert" className="mt-1 text-red-600">{err}</p>}
    </div>
  );
}
