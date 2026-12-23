'use client';
// Middle of the chat page: one chat's messages and the message box.
// The rows are in MessageRow.tsx, the box in Composer.tsx, the People panel in ChatDetails.tsx.
import { Fragment, useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { Me } from '@/shared/lib/api';
import type { ChatChannel, ChatMessage, ChatPerson } from './chat';
import MessageRow from './MessageRow';
import Composer from './Composer';
import Details from './ChatDetails';
import { fmtDay, todayIST, addDays } from '@/shared/ui/ui';
import { ChatIcon } from './Avatar';
import { Icon } from '@/shared/ui/icons';
import { canSee } from '@/shared/lib/modules';
import { botLine } from './bot';
import { PRESENCE_LABEL, typingText, type Presence } from './people';

const OLDER_RETRY_MS = 3000;
const dayOf = (iso: string) => new Date(iso).toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
function dayLabel(day: string) {
  const today = todayIST();
  if (day === today) return 'Today';
  if (day === addDays(today, -1)) return 'Yesterday';
  return fmtDay(day, day.slice(0, 4) !== today.slice(0, 4));
}

type Props = {
  me: Me; chat: ChatChannel; people: ChatPerson[]; messages: ChatMessage[]; hasMore: boolean; presence: Record<number, Presence>;
  typing: number[]; onTyping: () => void; // who is typing here now; I typed something
  onPerson: (userId: number) => void; // open someone's profile
  loadOlder: () => Promise<void>; onSend: (body: string, mentionIds: number[], fileIds: number[]) => Promise<void>;
  onChanged: (m: ChatMessage) => void; onBack: () => void; onChatChanged: () => void;
  onClose?: () => void; // shown in a window of its own (BotPanel): a ✕ instead of "Back to chats"
};

export default function MessagePane({ me, chat, people, messages, hasMore, presence, typing, onTyping, onPerson, loadOlder, onSend, onChanged, onBack, onChatChanged, onClose }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const loadingOlder = useRef(false);
  const keepFromBottom = useRef<number | null>(null); // after loading older ones: stay where you were
  const nearBottom = useRef(true);
  const olderFailedAt = useRef(0);
  const [olderErr, setOlderErr] = useState(false);
  const [details, setDetails] = useState(false);

  // Scroll: to the bottom when the chat opens; keep the place when older ones load at the top; follow new
  // messages only if you were already at the bottom (or sent it yourself).
  const lastId = messages[messages.length - 1]?.id;
  const lastMine = messages[messages.length - 1]?.sender_id === me.id;
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    if (keepFromBottom.current !== null) {
      el.scrollTop = el.scrollHeight - keepFromBottom.current;
      keepFromBottom.current = null;
    } else if (nearBottom.current || lastMine) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages.length, lastId, lastMine]);
  useEffect(() => {
    nearBottom.current = true;
    setDetails(false);
    setOlderErr(false);
  }, [chat.id]);

  async function onScroll() {
    const el = box.current;
    if (!el) return;
    nearBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    // After a failure (e.g. offline), wait OLDER_RETRY_MS before trying again
    if (el.scrollTop < 60 && hasMore && !loadingOlder.current && Date.now() - olderFailedAt.current > OLDER_RETRY_MS) {
      loadingOlder.current = true;
      keepFromBottom.current = el.scrollHeight - el.scrollTop;
      try {
        await loadOlder();
        setOlderErr(false);
      } catch {
        // Nothing was added: forget the saved place, or the next new message would jump there (PR #55 review)
        keepFromBottom.current = null;
        olderFailedAt.current = Date.now();
        setOlderErr(true);
      } finally {
        loadingOlder.current = false;
      }
    }
  }

  const botAi = chat.kind === 'bot' && canSee(me, 'bot_ai');
  const dmState = chat.dm_user ? presence[chat.dm_user.id] : undefined;
  const subtitle = chat.kind === 'dm' ? (dmState ? PRESENCE_LABEL[dmState] : 'Direct message')
    : chat.kind === 'bot' ? 'Your notifications, kept here after the bell is cleared'
      : chat.description || `${chat.member_count} people`;
  return (
    <div className="flex h-full min-w-0 flex-col">
      <div className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3">
        {!onClose && <button type="button" onClick={onBack} aria-label="Back to chats" className="rounded p-1 hover:bg-stone-100 md:hidden">←</button>}
        {chat.dm_user ? (
          <button type="button" onClick={() => onPerson(chat.dm_user!.id)} aria-label={`${chat.dm_user.name}: profile`} className="rounded-full">
            <ChatIcon kind={chat.kind} title={chat.title} dmUser={chat.dm_user} presence={dmState} />
          </button>
        ) : <ChatIcon kind={chat.kind} title={chat.title} dmUser={chat.dm_user} presence={dmState} />}
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-base font-bold text-slate-900">
            {chat.dm_user ? (
              <button type="button" onClick={() => onPerson(chat.dm_user!.id)} className="hover:underline">{chat.title}</button>
            ) : chat.kind === 'channel' ? `# ${chat.title}` : chat.title}
          </h2>
          <p className="truncate text-xs text-slate-500">{subtitle}</p>
        </div>
        {chat.kind !== 'dm' && chat.kind !== 'bot' && (
          <button type="button" onClick={() => setDetails(!details)} aria-expanded={details} className={`flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold ${details ? 'border-gold bg-gold/15 text-slate-900' : 'border-slate-200 text-slate-600 hover:bg-stone-100'}`}>
            <Icon name="users" className="h-4 w-4" />
            People ({chat.member_count})
          </button>
        )}
        {onClose && (
          <button type="button" onClick={onClose} aria-label={`Close ${chat.title}`} className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-slate-600 hover:bg-stone-100">
            <span aria-hidden>✕</span>
          </button>
        )}
      </div>
      {details && <Details me={me} chat={chat} people={people} presence={presence} onChanged={onChatChanged} onPerson={onPerson} />}

      <div ref={box} onScroll={onScroll} className="chat-area flex-1 overflow-y-auto px-3 py-2 md:px-5" aria-live="polite">
        {hasMore && !olderErr && <p className="py-2 text-center text-xs text-slate-400">Scroll up for older messages</p>}
        {hasMore && olderErr && <p role="alert" className="py-2 text-center text-xs text-red-600">Couldn&apos;t load older messages. Scroll up again to retry.</p>}
        {!hasMore && messages.length === 0 && <p className="py-8 text-center text-sm text-slate-400">No messages yet. Say hello!</p>}
        {messages.map((m, i) => {
          const prev = messages[i - 1];
          const newDay = !prev || dayOf(prev.created_at) !== dayOf(m.created_at);
          // Same person within 5 minutes: no repeated name line
          const sameRun = !newDay && prev && prev.sender_id === m.sender_id
            && new Date(m.created_at).getTime() - new Date(prev.created_at).getTime() < 5 * 60_000;
          return (
            <Fragment key={m.id}>
              {newDay && (
                <div className="my-3 flex items-center gap-2 text-xs font-semibold text-slate-500">
                  <span className="h-px flex-1 bg-stone-200" />
                  <span className="rounded-full border border-slate-200 bg-white px-2.5 py-0.5">{dayLabel(dayOf(m.created_at))}</span>
                  <span className="h-px flex-1 bg-stone-200" />
                </div>
              )}
              <MessageRow m={m} me={me} people={people} showName={!sameRun} readOnly={chat.archived} onChanged={onChanged} onPerson={onPerson} />
            </Fragment>
          );
        })}
      </div>

      <p aria-live="polite" className="h-5 truncate px-4 text-xs italic text-slate-500">
        {botAi ? botLine(messages[messages.length - 1], me.id) : typingText(people.filter((p) => typing.includes(p.id)).map((p) => p.name))}
      </p>
      {chat.archived ? (
        <p className="border-t bg-stone-50 px-3 py-3 text-center text-sm text-slate-500">This chat is archived. You can read it, but not send.</p>
      ) : (
        <Composer key={chat.id} me={me} chatId={chat.id} people={chat.kind === 'bot' ? [] : people} onSend={onSend} onTyping={onTyping}
          hint={botAi ? 'Ask in your own words, or /help' : chat.kind === 'bot' ? 'Ask KJS Bot. /help for the list' : undefined} />
      )}
    </div>
  );
}
