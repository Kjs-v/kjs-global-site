'use client';
// The KJS Bot window (opened by BotButton): the person's own bot chat, the same messages as on the Chat page.
// Saved in the database; the live connection (only while this is open) pushes new ones. If a push is missed, the
// newest page is asked again: after a reconnect, after a send without a live connection, and on the portal's
// 30-second check.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type Me } from '@/shared/lib/api';
import { useOnUpdate } from '@/shared/lib/updates';
import LoadError from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { chatUnreadChanged, useChatSocket, type ChatChannel, type ChatEvent, type ChatMessage, type ChatPage } from './chat';
import MessagePane from './MessagePane';
import { catchUp, lastId, replace, upsert, type Shown } from './messageList';

const nothing = () => undefined;

/** takeFocus: the person just opened it. Not when it only stayed open across /employee and /admin: they may be typing. */
export default function BotPanel({ me, takeFocus, onClose }: { me: Me; takeFocus: boolean; onClose: () => void }) {
  const [chat, setChat] = useState<ChatChannel | null>(null);
  const [shown, setShown] = useState<Shown>({ list: [], more: false, seen: 0 });
  const [err, setErr] = useState<unknown>(null);
  const [tries, setTries] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const id = chat?.id ?? null;

  useEffect(() => {
    let gone = false;
    setErr(null);
    (async () => {
      const c = await api<ChatChannel>('/chat/bot', { method: 'POST' }); // made on the first open
      const page = await api<ChatPage>(`/chat/channels/${c.id}/messages`);
      if (gone) return;
      setShown({ list: page.messages, more: page.has_more, seen: lastId(page.messages) });
      setChat(c);
    })().catch((e) => { if (!gone) setErr(e); });
    return () => { gone = true; };
  }, [tries]);

  // The keyboard goes to the message box; on a phone only to the window (its keyboard would cover the chat)
  useEffect(() => {
    if (!takeFocus) return;
    if (id === null) box.current?.focus();
    else if (window.matchMedia('(min-width: 640px)').matches) box.current?.querySelector('textarea')?.focus();
  }, [id, takeFocus]);

  const refresh = useCallback(() => {
    if (id === null) return;
    api<ChatPage>(`/chat/channels/${id}/messages`).then((page) => setShown((now) => catchUp(now, page))).catch(nothing);
  }, [id]);

  const changed = useCallback((m: ChatMessage) => setShown((now) => ({ ...now, list: replace(now.list, m) })), []);
  const onEvent = useCallback((e: ChatEvent) => {
    if (!('channel_id' in e) || e.channel_id !== id) return;
    if (e.type === 'message.new') setShown((now) => ({ ...now, list: upsert(now.list, e.message) }));
    else if (e.type === 'message.edited') changed(e.message);
    else if (e.type === 'message.deleted')
      setShown((now) => ({ ...now, list: now.list.map((x) => (x.id === e.message_id ? { ...x, deleted: true, body: '', mentions: [] } : x)) }));
    else if (e.type === 'reaction')
      setShown((now) => ({ ...now, list: now.list.map((x) => (x.id === e.message_id ? { ...x, reactions: e.reactions } : x)) }));
  }, [id, changed]);
  const { state: socket } = useChatSocket(onEvent, refresh);
  useOnUpdate(me.id, (u) => u.chat_last, refresh);

  // What is on screen is read, while this tab is in front
  const last = lastId(shown.list);
  const readUpTo = useRef(0);
  useEffect(() => {
    const read = () => {
      if (id === null || !last || readUpTo.current >= last || document.visibilityState !== 'visible') return;
      readUpTo.current = last;
      api(`/chat/channels/${id}/read`, { method: 'POST', body: { message_id: last } })
        .then(chatUnreadChanged).catch(() => { readUpTo.current = 0; });
    };
    read();
    document.addEventListener('visibilitychange', read);
    return () => document.removeEventListener('visibilitychange', read);
  }, [id, last]);

  const send = useCallback(async (body: string, mentionIds: number[], fileIds: number[]) => {
    const m = await api<ChatMessage>(`/chat/channels/${id}/messages`, { method: 'POST', body: { body, mention_ids: mentionIds, file_ids: fileIds } });
    setShown((now) => ({ ...now, list: upsert(now.list, m) }));
    if (socket !== 'live') refresh(); // the answer is saved with the question, but no push brings it
  }, [id, socket, refresh]);

  const first = shown.list[0]?.id;
  const loadOlder = useCallback(async () => {
    if (!first) return;
    const page = await api<ChatPage>(`/chat/channels/${id}/messages?before=${first}`);
    // Put in only if the top is still the one asked for (a catch-up may have started again from the newest page)
    setShown((now) => (now.list[0]?.id === first ? { ...now, list: [...page.messages, ...now.list], more: page.has_more } : now));
  }, [id, first]);

  return (
    <div ref={box} tabIndex={-1} className="flex min-h-0 flex-1 flex-col outline-none">
      {chat ? (
        <>
          {socket === 'logged_out' && <p role="alert" className="bg-red-50 px-3 py-1 text-center text-xs text-red-700">You have been logged out. Reload the page to log in again.</p>}
          <div className="min-h-0 flex-1">
            <MessagePane
              me={me} chat={chat} people={[]} messages={shown.list} hasMore={shown.more} presence={{}} typing={[]}
              onTyping={nothing} onPerson={nothing} loadOlder={loadOlder} onSend={send} onChanged={changed}
              onBack={onClose} onChatChanged={nothing} onClose={onClose}
            />
          </div>
        </>
      ) : (
        <>
          <button type="button" onClick={onClose} aria-label="Close KJS Bot" className="m-2 flex h-9 w-9 items-center justify-center self-end rounded-lg text-slate-600 hover:bg-stone-100">
            <span aria-hidden>✕</span>
          </button>
          {err ? <LoadError error={err} onRetry={() => setTries((n) => n + 1)} className="m-3" /> : <Loading />}
        </>
      )}
    </div>
  );
}
