'use client';
// Confirm / Cancel under a KJS Bot card ("Raise this ticket?"). The message says what would be saved; nothing is saved
// before Confirm. The server keeps the card's state (backend bot_cards.py): a second click changes nothing.
import { useRef, useState } from 'react';
import { api, SAVE_TIMEOUT_MS } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import type { ChatMessage } from './chat';

export default function BotCard({ m, onChanged }: { m: ChatMessage; onChanged: (m: ChatMessage) => void }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const sending = useRef(false); // `busy` shows only after the next draw: fast clicks would get past it
  const card = m.meta?.card;
  if (!card) return null;
  if (card.state !== 'pending') {
    const bad = card.state === 'failed' || card.state === 'unsure';
    return <p role="status" className={`text-xs font-semibold ${bad ? 'text-red-700' : card.state === 'done' ? 'text-forest' : 'text-slate-500'}`}>{card.note}</p>;
  }

  async function decide(confirm: boolean) {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setErr('');
    try {
      onChanged(await api<ChatMessage>(`/chat/bot/cards/${m.id}`, { method: 'POST', body: { confirm }, safeToRepeat: true /* the server saves a card once */, timeoutMs: SAVE_TIMEOUT_MS }));
    } catch (e) {
      setErr(`${errorText(e, 'No answer.')} You can press again: it is never saved twice.`);
    }
    sending.current = false;
    setBusy(false);
  }
  return (
    <div className="mt-1 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={busy} onClick={() => decide(true)} className="btn-gold px-3 py-1">{busy ? 'Saving…' : 'Confirm'}</button>
        <button type="button" disabled={busy} onClick={() => decide(false)} className="btn-ghost px-3 py-1">Cancel</button>
        <span className="text-slate-500">Or type what to change.</span>
      </div>
      {err && <p role="alert" className="mt-1 text-red-600">{err}</p>}
    </div>
  );
}
