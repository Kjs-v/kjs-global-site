'use client';
// One message in the chat: name line (with the person's icon), text, edit and delete for your own.
// Messages are shown as plain text only (React escapes them), never as HTML: that blocks XSS.
import { useState } from 'react';
import Link from 'next/link';
import { api, type Me } from '@/shared/lib/api';
import { BODY_MAX, mentionIds, mentionParts, type ChatMessage, type ChatPerson, type ChatReaction } from './chat';
import { errorText } from '@/shared/ui/LoadError';
import Avatar from './Avatar';
import { ReactButton, ReactionChips } from './Reactions';
import MessageFiles from './MessageFiles';
import BotActions from './BotActions';
import BotCard from './BotCard';
import { portalLink } from './botLink';

const timeOf = (iso: string) => new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });

/** The text with "@Name" of the people it mentions in bold. Still plain text: only React elements. */
function Body({ m, people }: { m: ChatMessage; people: ChatPerson[] }) {
  const names = people.filter((p) => m.mentions.includes(p.id)).map((p) => p.name);
  return <>{mentionParts(m.body, names).map((p, i) => (p.mention ? <strong key={i} className="text-amber-700">{p.text}</strong> : p.text))}</>;
}

export default function MessageRow({ m, me, people, showName, readOnly, onChanged, onPerson }: {
  m: ChatMessage; me: Me; people: ChatPerson[]; showName: boolean; readOnly: boolean;
  onChanged: (m: ChatMessage) => void; onPerson: (userId: number) => void;
}) {
  const mine = m.sender_id === me.id;
  const bot = m.sender_id === null; // KJS Bot: no profile to open, and a link to what it is about
  const sender = m.sender_id ?? 0;
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(m.body);
  const [askDelete, setAskDelete] = useState(false);
  const [err, setErr] = useState('');
  const mentionsMe = m.mentions.includes(me.id);

  async function save() {
    setErr('');
    try {
      const ids = mentionIds(text, people); // the mentions still in the text
      onChanged(await api<ChatMessage>(`/chat/messages/${m.id}`, { method: 'PATCH', body: { body: text, mention_ids: ids } }));
      setEditing(false);
    } catch (e) {
      setErr(errorText(e, 'Could not save.'));
    }
  }
  // Add my emoji, or take it back if it's already mine (the server answers with the message's reactions)
  async function react(emoji: string) {
    setErr('');
    const mineAlready = (m.reactions ?? []).some((r) => r.emoji === emoji && r.user_ids.includes(me.id));
    const url = `/chat/messages/${m.id}/reactions`;
    try {
      const r = await api<{ reactions: ChatReaction[] }>(
        mineAlready ? `${url}?emoji=${encodeURIComponent(emoji)}` : url,
        mineAlready ? { method: 'DELETE' } : { method: 'POST', body: { emoji } },
      );
      onChanged({ ...m, reactions: r.reactions });
    } catch (e) {
      setErr(errorText(e, 'Could not react.'));
    }
  }
  async function remove() {
    setErr('');
    try {
      await api(`/chat/messages/${m.id}`, { method: 'DELETE' });
      onChanged({ ...m, deleted: true, body: '', mentions: [] });
    } catch (e) {
      setErr(errorText(e, 'Could not delete.'));
    }
    setAskDelete(false);
  }

  // A bubble: mine on the right in gold, everyone else's on the left. A message that @mentions me gets a gold ring
  // (not a gold fill, so it never looks like my own). The same person within 5 minutes: bubbles stack, no name line.
  const bubble = `chat-bubble ${mine ? 'chat-mine' : 'chat-theirs'} ${mentionsMe && !m.deleted ? 'ring-2 ring-gold/70' : ''}`;
  return (
    <div className={`group relative flex gap-2 px-1 ${mine ? 'flex-row-reverse' : ''} ${showName ? 'mt-3' : 'mt-1'}`}>
      <div className="w-9 shrink-0">
        {showName && (bot ? (
          <Avatar id={0} name={m.sender_name} />
        ) : (
          <button type="button" onClick={() => onPerson(sender)} aria-label={`${m.sender_name}: profile`} className="rounded-full">
            <Avatar id={sender} name={m.sender_name} />
          </button>
        ))}
      </div>
      <div className={`flex min-w-0 max-w-[75%] flex-col ${mine ? 'items-end' : 'items-start'}`}>
      {showName && (
        <p className="pb-0.5 text-xs">
          {bot
            ? <span className="font-semibold text-slate-800">{m.sender_name}</span>
            : <button type="button" onClick={() => onPerson(sender)} className="font-semibold text-slate-800 hover:underline">{m.sender_name}</button>}
          <span className="ml-2 text-slate-500">{timeOf(m.created_at)}</span>
        </p>
      )}
      {editing ? (
        <div className="w-[28rem] max-w-full space-y-1 py-1">
          <textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={me.limits?.chat_body_max ?? BODY_MAX} rows={2} className="input" aria-label="Edit message" />
          <div className="flex gap-2 text-xs">
            <button type="button" onClick={save} className="btn-gold px-3 py-1">Save</button>
            <button type="button" onClick={() => { setEditing(false); setText(m.body); }} className="btn-ghost px-3 py-1">Cancel</button>
          </div>
        </div>
      ) : m.deleted ? (
        <p className="chat-bubble chat-theirs text-sm italic text-slate-500">Message deleted</p>
      ) : m.body ? ( // a message with only files has no text line
        <p className={`${bubble} whitespace-pre-wrap break-words text-sm text-slate-800`}>
          <Body m={m} people={people} />
          {m.edited_at && <span className="ml-1 text-[10px] text-slate-400">(edited)</span>}
        </p>
      ) : null}
      {!m.deleted && !editing && <MessageFiles files={m.files ?? []} />}
      {bot && portalLink(m.meta?.link) && (
        <Link href={m.meta!.link!} className="text-xs font-semibold text-forest underline">Open</Link>
      )}
      {bot && <BotActions m={m} onChanged={onChanged} />}
      {bot && <BotCard m={m} onChanged={onChanged} />}
      {!m.deleted && <ReactionChips reactions={m.reactions ?? []} meId={me.id} people={people} disabled={readOnly} onToggle={react} />}
      {err && <p role="alert" className="text-xs text-red-600">{err}</p>}
      </div>
      {/* The hover bar sits on the free side, away from the bubble: left of mine, right of everyone else's */}
      {!m.deleted && !editing && !readOnly && (
        <div className={`absolute top-0 hidden items-center gap-1 rounded-lg border border-slate-200 bg-white px-1 py-0.5 text-xs shadow-sm group-focus-within:flex group-hover:flex ${mine ? 'left-1' : 'right-1'}`}>
          <ReactButton onPick={react} openTo={mine ? 'right' : 'left'} />
          {!mine ? null : askDelete ? (
            <>
              <span className="py-0.5">Delete?</span>
              <button type="button" onClick={remove} className="px-1 font-semibold text-red-600">Yes</button>
              <button type="button" onClick={() => setAskDelete(false)} className="px-1">No</button>
            </>
          ) : (
            <>
              <button type="button" onClick={() => { setText(m.body); setEditing(true); }} className="px-1 hover:underline">Edit</button>
              <button type="button" onClick={() => setAskDelete(true)} className="px-1 text-red-600 hover:underline">Delete</button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

