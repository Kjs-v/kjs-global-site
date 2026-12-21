'use client';
// The message box under a chat: text, @mentions, emojis (😊) and files (📎, drag and drop, or paste a picture).
import { useRef, useState } from 'react';
import type { Me } from '@/shared/lib/api';
import { BODY_MAX, mentionIds, type ChatPerson } from './chat';
import { errorText } from '@/shared/ui/LoadError';
import { AttachmentChips, useAttachments } from './Attachments';
import EmojiPicker from './EmojiPicker';

type OnSend = (body: string, mentionIds: number[], fileIds: number[]) => Promise<void>;

/** The message box. Enter sends, Shift+Enter adds a line, "@" opens the people picker. */
export default function Composer({ me, chatId, people, onSend, onTyping, hint }: {
  me: Me; chatId: number; people: ChatPerson[]; onSend: OnSend; onTyping: () => void; // onTyping: the page paces the signal
  hint?: string; // the box's placeholder (the KJS Bot chat: "Type /help")
}) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [query, setQuery] = useState<string | null>(null); // the letters after "@", while picking
  const [pick, setPick] = useState(0);
  const area = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const [emojiOpen, setEmojiOpen] = useState(false);
  const [dragging, setDragging] = useState(false);
  const files = useAttachments(chatId, me.id);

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
  // The emoji goes where the cursor is
  function addEmoji(emoji: string) {
    const el = area.current;
    const at = el?.selectionStart ?? text.length;
    const next = text.slice(0, at) + emoji + text.slice(el?.selectionEnd ?? at);
    setText(next.slice(0, me.limits?.chat_body_max ?? BODY_MAX));
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(at + emoji.length, at + emoji.length);
    });
  }
  // The box empties at once, so you can type the next message while this one is sent (like Teams).
  // If sending fails, the text comes back (when the box is still empty), so nothing typed is lost. Files stay
  // until the message is sent. A message may be files only.
  async function send() {
    const body = text.trim();
    const fileIds = files.ids;
    if ((!body && fileIds.length === 0) || busy || files.uploading) return;
    setBusy(true);
    setErr('');
    setText('');
    setQuery(null);
    try {
      await onSend(body, mentionIds(body, others), fileIds);
      files.sent(fileIds);
    } catch (e) {
      setErr(errorText(e, 'Could not send.'));
      setText((now) => (now ? now : body));
    } finally {
      setBusy(false);
    }
  }
  function dropped(e: React.DragEvent) {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files.length) files.add([...e.dataTransfer.files]);
  }
  function pasted(e: React.ClipboardEvent) {
    const pics = [...e.clipboardData.files];
    if (pics.length) {
      e.preventDefault(); // a pasted screenshot becomes a file, not text
      files.add(pics);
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
    <div
      className={`relative border-t border-slate-200 px-2 pb-3 pt-2 md:px-4 ${dragging ? 'bg-amber-50 ring-2 ring-inset ring-amber-300' : 'bg-white'}`}
      onDragOver={(e) => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); setDragging(true); } }}
      onDragLeave={() => setDragging(false)} onDrop={dropped}
    >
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
      <AttachmentChips items={files.items} onRemove={files.remove} />
      {emojiOpen && <EmojiPicker className="absolute bottom-full right-2 mb-1" onPick={addEmoji} onClose={() => setEmojiOpen(false)} />}
      {/* One rounded bar: attach, the text, emoji and send inside it; a gold ring while you type */}
      <div className="flex items-end gap-1 rounded-2xl border border-slate-300 bg-white p-1.5 shadow-sm transition focus-within:border-gold focus-within:ring-4 focus-within:ring-gold/20">
        <input ref={picker} type="file" multiple hidden onChange={(e) => { files.add([...(e.target.files ?? [])]); e.target.value = ''; }} />
        <button type="button" onClick={() => picker.current?.click()} aria-label="Attach files" title="Attach files" className="rounded-xl p-2 text-lg leading-none text-slate-500 hover:bg-stone-100">📎</button>
        <textarea
          ref={area} value={text} rows={rows} maxLength={me.limits?.chat_body_max ?? BODY_MAX}
          onChange={(e) => changed(e.target.value)} onKeyDown={onKey} onPaste={pasted}
          placeholder={hint ?? 'Type a message. Enter sends, Shift+Enter for a new line, @ to mention.'}
          aria-label="Message" className="min-w-0 flex-1 resize-none self-center bg-transparent px-1 py-1.5 text-base text-slate-900 outline-none placeholder:text-slate-400 md:text-sm"
        />
        <button type="button" onClick={() => setEmojiOpen(!emojiOpen)} aria-label="Add an emoji" aria-expanded={emojiOpen} title="Emoji" className="rounded-xl p-2 text-lg leading-none hover:bg-stone-100">😊</button>
        <button type="button" onClick={send} disabled={busy || files.uploading || (!text.trim() && files.ids.length === 0)}
          aria-label={files.uploading ? undefined : 'Send'} title="Send" className="btn-gold h-10 min-w-10 rounded-xl px-2.5 shadow-sm">
          {files.uploading ? 'Uploading…' : (
            <svg aria-hidden viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
          )}
        </button>
      </div>
    </div>
  );
}

