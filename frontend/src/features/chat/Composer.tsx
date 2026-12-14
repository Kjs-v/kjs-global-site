'use client';
// The message box under a chat.
import { useRef, useState } from 'react';
import type { Me } from '@/shared/lib/api';
import { BODY_MAX, mentionIds, type ChatPerson } from './chat';
import { errorText } from '@/shared/ui/LoadError';

type OnSend = (body: string, mentionIds: number[]) => Promise<void>;

/** The message box. Enter sends, Shift+Enter adds a line, "@" opens the people picker. */
export default function Composer({ me, people, onSend, onTyping }: {
  me: Me; people: ChatPerson[]; onSend: OnSend; onTyping: () => void; // onTyping: the page paces the signal
}) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [query, setQuery] = useState<string | null>(null); // the letters after "@", while picking
  const [pick, setPick] = useState(0);
  const area = useRef<HTMLTextAreaElement>(null);

  const others = people.filter((p) => p.id !== me.id);
  const matches = query === null ? [] : others.filter((p) => p.name.toLowerCase().startsWith(query.toLowerCase())).slice(0, 6);

  function changed(value: string) {
    setText(value);
    if (value.trim()) onTyping();
    const caret = area.current?.selectionStart ?? value.length;
    const m = /(?:^|\s)@([^\s@]*)$/.exec(value.slice(0, caret));
    setQuery(m ? m[1] : null);
    setPick(0);
  }
  function choose(p: ChatPerson) {
    const el = area.current;
    const caret = el?.selectionStart ?? text.length;
    const before = text.slice(0, caret).replace(/@([^\s@]*)$/, `@${p.name} `);
    const next = before + text.slice(caret);
    setText(next);
    setQuery(null);
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(before.length, before.length);
    });
  }
  // The box empties at once, so you can type the next message while this one is sent (like Teams).
  // If sending fails, the text comes back (when the box is still empty), so nothing typed is lost.
  async function send() {
    const body = text.trim();
    if (!body || busy) return;
    setBusy(true);
    setErr('');
    setText('');
    setQuery(null);
    try {
      await onSend(body, mentionIds(body, others));
    } catch (e) {
      setErr(errorText(e, 'Could not send.'));
      setText((now) => (now ? now : body));
    } finally {
      setBusy(false);
    }
  }
  function onKey(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (matches.length) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        setPick((i) => (i + (e.key === 'ArrowDown' ? 1 : matches.length - 1)) % matches.length);
        return;
      }
      if (e.key === 'Enter' || e.key === 'Tab') {
        e.preventDefault();
        choose(matches[pick]);
        return;
      }
      if (e.key === 'Escape') {
        setQuery(null);
        return;
      }
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send();
    }
  }

  const rows = Math.min(6, Math.max(1, text.split('\n').length));
  return (
    <div className="relative border-t p-2">
      {matches.length > 0 && (
        <ul role="listbox" aria-label="Mention someone" className="absolute bottom-full left-2 mb-1 w-60 overflow-hidden rounded-lg border bg-white shadow-lg">
          {matches.map((p, i) => (
            <li key={p.id} role="option" aria-selected={i === pick}>
              <button type="button" onMouseDown={(e) => { e.preventDefault(); choose(p); }} className={`w-full px-3 py-1.5 text-left text-sm ${i === pick ? 'bg-gold/15' : 'hover:bg-stone-50'}`}>
                @{p.name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {err && <p role="alert" className="pb-1 text-xs text-red-600">{err}</p>}
      <div className="flex items-end gap-2">
        <textarea
          ref={area} value={text} rows={rows} maxLength={me.limits?.chat_body_max ?? BODY_MAX}
          onChange={(e) => changed(e.target.value)} onKeyDown={onKey}
          placeholder="Type a message. Enter sends, Shift+Enter for a new line, @ to mention."
          aria-label="Message" className="input resize-none"
        />
        <button type="button" onClick={send} disabled={busy || !text.trim()} className="btn-gold">Send</button>
      </div>
    </div>
  );
}

