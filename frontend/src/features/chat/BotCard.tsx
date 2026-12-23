'use client';
// Confirm / Cancel under a KJS Bot card ("Raise this ticket?"). The message says what would be saved; nothing is saved
// before Confirm. The server keeps the card's state (backend bot_cards.py): a second click changes nothing.
import { usePathname, useRouter } from 'next/navigation';
import { useRef, useState } from 'react';
import { api, SAVE_TIMEOUT_MS, type Me } from '@/shared/lib/api';
import { FALLBACK_DRAFT_HOURS, draftKey, draftStore, readSaved } from '@/shared/lib/drafts';
import { shownDraft, startGuide } from '@/shared/lib/guide';
import { okToLeave } from '@/shared/lib/leave-guard';
import { useMe } from '@/shared/lib/me';
import { errorText } from '@/shared/ui/LoadError';
import type { ChatMessage } from './chat';

// "Show me": which form fills itself in, and its page
const GUIDES: Record<string, { form: string; page: string }> = { raise_ticket: { form: 'new-ticket', page: '/employee/tasks' } };

/** The form opened by Show me was left before it was sent (a reload, another page): its draft is still in this browser.
 *  Sent or cancelled: the draft is gone, so the same thing can't be raised a second time from here. */
function draftLeft(me: Me, form: string): boolean {
  const s = draftStore();
  return !!s && readSaved(s, draftKey(me.id, form), me.draft_hours ?? FALLBACK_DRAFT_HOURS, Date.now()) !== null;
}

export default function BotCard({ m, onChanged }: { m: ChatMessage; onChanged: (m: ChatMessage) => void }) {
  const router = useRouter();
  const me = useMe();
  usePathname(); // leaving the form's page draws this again: "Open the form again" may be needed now
  const [key] = useState(() => `${Date.now()}-${Math.random()}`.slice(0, 40)); // this tab's click on Show me
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const sending = useRef(false); // `busy` shows only after the next draw: fast clicks would get past it
  const card = m.meta?.card;
  if (!card) return null;
  const guide = card.guided && card.action ? GUIDES[card.action] : undefined;
  const openForm = (again: boolean) => {
    if (!guide) return;
    startGuide({ form: guide.form, id: m.id, values: card.values ?? {}, again });
    router.push(guide.page);
  };
  const unfinished = () => card.state === 'shown' && !!guide && draftLeft(me, `${guide.form}-${shownDraft(m.id)}`);
  if (card.state !== 'pending') {
    const bad = card.state === 'failed' || card.state === 'unsure';
    return (
      <div className="text-xs">
        <p role="status" className={`font-semibold ${bad ? 'text-red-700' : card.state === 'done' ? 'text-forest' : 'text-slate-500'}`}>{card.note}</p>
        {unfinished() && (
          <button type="button" onClick={() => { if (!unfinished()) setErr('That form is finished already.'); else if (okToLeave()) openForm(true); }} className="font-semibold text-forest underline">
            Open the form again
          </button>
        )}
        {err && <p role="alert" className="mt-1 text-red-600">{err}</p>}
      </div>
    );
  }

  async function decide(confirm: boolean, show = false) {
    if (sending.current) return;
    if (show && !okToLeave()) return; // a half-filled form on this page: ask before the card is used up
    sending.current = true;
    setBusy(true);
    setErr('');
    try {
      const now = await api<ChatMessage>(`/chat/bot/cards/${m.id}`, { method: 'POST', body: { confirm, show: show ? key : '' }, safeToRepeat: true /* the server saves a card once */, timeoutMs: SAVE_TIMEOUT_MS });
      onChanged(now);
      // Only the click that counted: a second tab must not open the same ticket too
      if (show && now.meta?.card?.state === 'shown' && now.meta.card.shown_to === key) openForm(false);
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
        {guide && <button type="button" disabled={busy} onClick={() => decide(false, true)} title="Opens the real form and fills it in step by step" className="btn-ghost px-3 py-1">Show me</button>}
        <span className="text-slate-500">Or type what to change.</span>
      </div>
      {err && <p role="alert" className="mt-1 text-red-600">{err}</p>}
    </div>
  );
}
