'use client';
// KJS Chat (our own Teams): channels, group chats and direct messages, live.
// 1. Everything is saved in the database; the live connection only pushes changes (features/chat/chat.ts).
// 2. After a dropped connection it fetches what it missed (after=<last id>), plus the newest 50 again so
//    edits and deletes made meanwhile show. (Older ones than that update on the next reload: accepted.)
// 3. ?c=<id> opens a chat (links in @mention notifications use it).
// Plan and rules: docs/tempV.md, "KJS Chat".
import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useMe } from '@/shared/lib/me';
import ChatList from './ChatList';
import MessagePane from './MessagePane';
import NewChat from './NewChat';
import ProfilePanel from './ProfilePanel';
import { usePresence } from './usePresence';
import { useTyping } from './useTyping';
import Loading from '@/shared/ui/Loading';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { api, ApiFailure } from '@/shared/lib/api';
import { useOnUpdate } from '@/shared/lib/updates';
import {
  chatUnreadChanged, useChatSocket,
  type ChatChannel, type ChatEvent, type ChatLast, type ChatMessage, type ChatPage, type ChatPerson,
} from './chat';

/** Replace by id, only if it's on screen. For edits and deletes: an edit of an older message that isn't
 *  loaded must not be added (it would jump to the top and break "load older": PR #55 review). */
function replace(list: ChatMessage[], m: ChatMessage): ChatMessage[] {
  // An edit event carries no reactions: keep the ones on screen
  return list.some((x) => x.id === m.id) ? list.map((x) => (x.id === m.id ? { ...m, reactions: m.reactions ?? x.reactions } : x)) : list;
}

/** Add or replace by id, oldest first (the same message can come from our POST and the live event).
 *  For NEW messages only; edits use replace(). */
function upsert(list: ChatMessage[], m: ChatMessage): ChatMessage[] {
  const i = list.findIndex((x) => x.id === m.id);
  if (i >= 0) return list.map((x) => (x.id === m.id ? { ...m, reactions: m.reactions ?? x.reactions } : x));
  return [...list, m].sort((a, b) => a.id - b.id);
}
/** The chat list's last-message line, from a live or just-sent message (the list cuts it to fit). */
const lastOf = (m: ChatMessage): ChatLast => ({
  text: m.body.split(/\s+/).join(' '), at: m.created_at, sender_id: m.sender_id, sender_name: m.sender_name, deleted: m.deleted,
  files: m.files?.length ?? 0,
});
const visible = () => document.visibilityState === 'visible';
const REFRESH_MS = 500;

function ChatPageInner() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const activeId = Number(params.get('c')) || null;

  const [chats, setChats] = useState<ChatChannel[] | null>(null);
  const [chatsErr, setChatsErr] = useState<unknown>(null);
  const [active, setActive] = useState<ChatChannel | null>(null);
  const [people, setPeople] = useState<ChatPerson[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [openErr, setOpenErr] = useState<unknown>(null);
  const [newChat, setNewChat] = useState(false);
  const [profileId, setProfileId] = useState<number | null>(null); // the person whose profile is open
  const { states: presence, load: loadPresence, set: setPresence, typing: typingTimes } = usePresence(); // the status dots
  const { map: typingMap, heard: heardTyping, stopped: stoppedTyping } = useTyping(typingTimes.show);
  const toast = useToast();

  // The newest values, for the live-event handler (it is set up once)
  const activeRef = useRef<number | null>(null);
  activeRef.current = activeId;
  const chatsRef = useRef<ChatChannel[] | null>(null);
  chatsRef.current = chats;
  const lastIdRef = useRef(0);
  lastIdRef.current = messages[messages.length - 1]?.id ?? 0;
  const readUpTo = useRef<Record<number, number>>({}); // what we already told the server we read
  const opening = useRef(0); // only the newest chat opened counts

  const loadChats = useCallback(() => {
    setChatsErr(null);
    api<ChatChannel[]>('/chat/channels').then(setChats).catch(setChatsErr);
  }, []);
  useEffect(() => loadChats(), [loadChats]);

  // Each re-count scans all my chats on the server, and events can come in bursts: at most one list reload
  // and one sidebar re-count every REFRESH_MS (PR #55 review).
  const timers = useRef<{ chats?: ReturnType<typeof setTimeout>; unread?: ReturnType<typeof setTimeout> }>({});
  const soon = useCallback((which: 'chats' | 'unread') => {
    if (timers.current[which]) return; // one is already on its way
    timers.current[which] = setTimeout(() => {
      timers.current[which] = undefined;
      if (which === 'chats') loadChats();
      else chatUnreadChanged();
    }, REFRESH_MS);
  }, [loadChats]);
  useEffect(() => {
    const t = timers.current;
    return () => { clearTimeout(t.chats); clearTimeout(t.unread); };
  }, []);

  const loadDetails = useCallback(async (id: number) => {
    const c = await api<ChatChannel>(`/chat/channels/${id}`);
    if (activeRef.current !== id) return;
    setActive(c);
    setPeople(c.members ?? []);
  }, []);

  // Open the chat in the URL
  useEffect(() => {
    const n = ++opening.current;
    setActive(null);
    setMessages([]);
    setHasMore(false);
    setOpenErr(null);
    if (!activeId) return;
    Promise.all([api<ChatChannel>(`/chat/channels/${activeId}`), api<ChatPage>(`/chat/channels/${activeId}/messages`)])
      .then(([c, page]) => {
        if (n !== opening.current) return;
        setActive(c);
        setPeople(c.members ?? []);
        // Merge, don't replace: a live message may have arrived while this page was loading (PR #55 review)
        setMessages((list) => page.messages.reduce(upsert, list.filter((x) => x.channel_id === activeId)));
        setHasMore(page.has_more);
      })
      .catch((e) => n === opening.current && setOpenErr(e));
  }, [activeId]);

  const select = useCallback((id: number | null) => {
    router.replace(id ? `${pathname}?c=${id}` : pathname);
  }, [router, pathname]);

  // Mark read: when the open chat shows a message we haven't reported yet, and the tab is in front
  const markRead = useCallback(() => {
    const id = activeRef.current;
    const last = lastIdRef.current;
    if (!id || !last || !visible() || (readUpTo.current[id] ?? 0) >= last) return;
    readUpTo.current[id] = last;
    setChats((cs) => cs?.map((c) => (c.id === id ? { ...c, unread: 0 } : c)) ?? cs);
    api(`/chat/channels/${id}/read`, { method: 'POST', body: { message_id: last } })
      .then(() => soon('unread'))
      .catch(() => { readUpTo.current[id] = 0; }); // try again next time
  }, [soon]);
  useEffect(markRead, [markRead, activeId, messages.length, active]);
  useEffect(() => {
    document.addEventListener('visibilitychange', markRead);
    return () => document.removeEventListener('visibilitychange', markRead);
  }, [markRead]);

  // Live events
  const onEvent = useCallback((e: ChatEvent) => {
    switch (e.type) {
      case 'message.new': {
        const m = e.message;
        const here = e.channel_id === activeRef.current;
        if (m.sender_id !== null) stoppedTyping(e.channel_id, m.sender_id); // their message is here: no longer "typing…"
        if (here) setMessages((list) => upsert(list, m));
        if (!chatsRef.current?.some((c) => c.id === e.channel_id)) {
          soon('chats'); // a chat I was just added to
        } else {
          const unseen = m.sender_id !== me.id && !(here && visible());
          setChats((cs) => cs?.map((c) => (c.id === e.channel_id
            ? { ...c, last_message_id: m.id, last: lastOf(m), unread: (c.unread ?? 0) + (unseen ? 1 : 0) } : c)) ?? cs);
        }
        if (m.sender_id !== me.id) soon('unread');
        break;
      }
      case 'message.edited':
        if (e.channel_id === activeRef.current) setMessages((list) => replace(list, e.message));
        setChats((cs) => cs?.map((c) => (c.last_message_id === e.message.id ? { ...c, last: lastOf(e.message) } : c)) ?? cs);
        break;
      case 'message.deleted':
        if (e.channel_id === activeRef.current) {
          setMessages((list) => list.map((x) => (x.id === e.message_id ? { ...x, deleted: true, body: '', mentions: [] } : x)));
        }
        soon('chats'); // a deleted unread message no longer counts
        soon('unread');
        break;
      case 'read': // read in one of my tabs
        // This tab already knows (it did the reading itself, or heard it already): nothing to do.
        // Another tab of mine read further: update the counts here too.
        if ((readUpTo.current[e.channel_id] ?? 0) >= e.message_id) break;
        readUpTo.current[e.channel_id] = e.message_id;
        soon('chats');
        soon('unread');
        break;
      case 'typing':
        if (e.user_id !== me.id) heardTyping(e.channel_id, e.user_id);
        break;
      case 'reaction':
        if (e.channel_id === activeRef.current) {
          setMessages((list) => list.map((x) => (x.id === e.message_id ? { ...x, reactions: e.reactions } : x)));
        }
        break;
      case 'presence':
        setPresence(e.user_id, e.state);
        break;
      case 'channel.changed':
        soon('chats');
        loadPresence(); // new people to show a dot for
        if (e.channel_id === activeRef.current) {
          loadDetails(e.channel_id).catch((err) => {
            if (err instanceof ApiFailure && err.status === 404) select(null); // I left or was removed
          });
        }
        break;
    }
  }, [me.id, soon, loadDetails, select, setPresence, loadPresence, heardTyping, stoppedTyping]);

  // Every time the connection opens (the first time too): fetch what may have been missed
  const onConnect = useCallback(() => {
    soon('chats');
    loadPresence(); // statuses may have changed while the connection was down
    const id = activeRef.current;
    if (!id) return;
    const last = lastIdRef.current;
    // 1. New messages since the last one we have. Skipped while the chat is still loading (last = 0):
    //    "after 0" would fetch the OLDEST page (chat.ini page_max). 2. The newest 50 again: edits and deletes made while the
    //    connection was down only show this way (their live events were lost).
    Promise.all([
      last ? api<ChatPage>(`/chat/channels/${id}/messages?after=${last}&limit=${me.limits?.chat_page_max ?? 100}`) : Promise.resolve(null),
      api<ChatPage>(`/chat/channels/${id}/messages`),
    ])
      .then(([missed, newest]) => {
        if (activeRef.current !== id) return;
        if (!missed) {
          setMessages((list) => newest.messages.reduce(upsert, list.filter((x) => x.channel_id === id)));
          return;
        }
        if (missed.has_more) {
          // Missed more than 100: start again from the newest page (scrolling up loads the rest)
          setMessages(newest.messages);
          setHasMore(newest.has_more);
          return;
        }
        setMessages((list) => [...missed.messages, ...newest.messages].reduce(upsert, list));
      })
      .catch(() => undefined);
  }, [soon, me.limits?.chat_page_max, loadPresence]);

  const { state: socket, send: sendSignal } = useChatSocket(onEvent, onConnect);
  // "typing…": tell the others at most once per typing_send_seconds per chat (the server keeps the same pace)
  const lastTyped = useRef<Record<number, number>>({});
  const typed = useCallback(() => {
    const id = activeRef.current;
    const now = Date.now();
    if (!id || now - (lastTyped.current[id] ?? 0) < typingTimes.send * 1000) return;
    lastTyped.current[id] = now;
    sendSignal({ type: 'typing', channel_id: id });
  }, [sendSignal, typingTimes.send]);
  const typingIds = (channelId: number) => Object.keys(typingMap[channelId] ?? {}).map(Number);
  // Without a live connection (on Vercel, until server push), the portal's 30-second check notices new
  // messages: when the newest message in my chats changes (muted chats too; my own reads don't move it),
  // catch up the same way as after a reconnect.
  useOnUpdate(me.id, (u) => u.chat_last, onConnect);

  const loadOlder = useCallback(async () => {
    const id = activeRef.current;
    const first = messages[0]?.id;
    if (!id || !first) return;
    const page = await api<ChatPage>(`/chat/channels/${id}/messages?before=${first}`);
    if (activeRef.current !== id) return;
    setMessages((list) => [...page.messages, ...list]);
    setHasMore(page.has_more);
  }, [messages]);

  const send = useCallback(async (body: string, mentionIds: number[], fileIds: number[]) => {
    const id = activeRef.current;
    if (!id) return;
    const m = await api<ChatMessage>(`/chat/channels/${id}/messages`, { method: 'POST', body: { body, mention_ids: mentionIds, file_ids: fileIds } });
    lastTyped.current[id] = 0; // the next message's typing is told at once
    if (activeRef.current === id) setMessages((list) => upsert(list, m));
    setChats((cs) => cs?.map((c) => (c.id === id ? { ...c, last_message_id: m.id, last: lastOf(m) } : c)) ?? cs);
  }, []);

  // My own edit or delete, once the server confirmed it: shown at once, without waiting for the live
  // event (which may not come if the connection is down).
  const changed = useCallback((m: ChatMessage) => {
    if (m.channel_id === activeRef.current) setMessages((list) => replace(list, m));
  }, []);

  // The same functions on every redraw, so the dialog doesn't set itself up again on each live event
  const closeNewChat = useCallback(() => setNewChat(false), []);
  const newChatDone = useCallback((c: ChatChannel) => { setNewChat(false); loadChats(); select(c.id); }, [loadChats, select]);
  // "Start a chat" in the search results: opens (or finds) the DM with that person
  const openDm = useCallback((userId: number) => {
    setProfileId(null);
    api<ChatChannel>(`/chat/dm/${userId}`, { method: 'POST' }).then(newChatDone)
      .catch((e) => toast(errorText(e, 'Could not start the chat.'), 'error'));
  }, [newChatDone, toast]);

  if (chatsErr) return <LoadError error={chatsErr} onRetry={loadChats} />;
  if (chats === null) return <Loading />;

  return (
    // Fills the screen under the portal header (2.75rem; 3.5rem in the new look) and the page padding (1rem / 2rem each side)
    // From md up: rounder, a deeper shadow, and the list and the chat as two panels inside it (the padding is inside
    // the same height). On a phone only one panel shows, so it keeps the full width.
    <div className="card relative flex h-[calc(100dvh-2.75rem-2rem)] overflow-hidden md:h-[calc(100dvh-2.75rem-4rem)] md:gap-2 md:rounded-[1.375rem] md:p-2 md:shadow-[0_1px_2px_rgb(16_24_40/0.04),0_12px_32px_-8px_rgb(16_24_40/0.16)] newlook:h-[calc(100dvh-3.5rem-2rem)] newlook:md:h-[calc(100dvh-3.5rem-4rem)]">
      <aside className={`chat-panel w-full shrink-0 overflow-hidden md:block md:w-80 md:rounded-2xl ${activeId ? 'hidden' : 'block'}`}>
        <ChatList
          chats={chats} activeId={activeId} meId={me.id} presence={presence} typingIn={typingIds}
          onSelect={select} onNew={() => setNewChat(true)} onOpenDm={openDm}
        />
      </aside>
      <section className={`min-w-0 flex-1 flex-col overflow-hidden md:rounded-2xl md:border md:border-slate-200 ${activeId ? 'flex' : 'hidden md:flex'}`}>
        {socket === 'offline' && <p role="status" className="bg-amber-50 px-3 py-1 text-center text-xs text-amber-800">Reconnecting… messages you send are still saved.</p>}
        {socket === 'logged_out' && <p role="alert" className="bg-red-50 px-3 py-1 text-center text-xs text-red-700">You have been logged out. Reload the page to log in again.</p>}
        {!activeId && <p className="m-auto p-6 text-center text-sm text-slate-400">Pick a chat on the left, or press + to start one.</p>}
        {activeId && !!openErr && (
          <div className="m-auto p-6 text-center text-sm">
            <p className="text-slate-600">{openErr instanceof ApiFailure && openErr.status === 404 ? 'This chat was not found, or you are not in it.' : 'Could not open this chat.'}</p>
            <button type="button" onClick={() => select(null)} className="btn-ghost mt-3">Back to chats</button>
          </div>
        )}
        {activeId && !openErr && !active && <Loading />}
        {active && (
          <MessagePane
            me={me} chat={active} people={people} messages={messages} hasMore={hasMore} presence={presence}
            typing={typingIds(active.id)} onTyping={typed} onPerson={setProfileId}
            loadOlder={loadOlder} onSend={send} onChanged={changed} onBack={() => select(null)}
            onChatChanged={() => { loadChats(); loadDetails(active.id).catch(() => select(null)); }}
          />
        )}
      </section>
      {profileId !== null && (
        <ProfilePanel
          key={profileId} userId={profileId} meId={me.id} presence={presence[profileId]}
          onClose={() => setProfileId(null)} onMessage={openDm} onPerson={setProfileId}
        />
      )}
      {newChat && (
        <NewChat meId={me.id} onClose={closeNewChat} onDone={newChatDone} />
      )}
    </div>
  );
}

export default function ChatPage() {
  // useSearchParams needs a Suspense boundary (Next 16: otherwise the whole page renders on the client only)
  return (
    <Suspense fallback={<Loading />}>
      <ChatPageInner />
    </Suspense>
  );
}
