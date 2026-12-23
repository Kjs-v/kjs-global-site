// The messages on screen, kept in order: shared by the chat page (ChatPage.tsx) and the KJS Bot window (BotPanel.tsx).
import type { ChatMessage, ChatPage } from './chat';

/** Replace by id, only if it's on screen. For edits and deletes: an edit of an older message that isn't
 *  loaded must not be added (it would jump to the top and break "load older": PR #55 review). */
export function replace(list: ChatMessage[], m: ChatMessage): ChatMessage[] {
  // An edit event carries no reactions: keep the ones on screen
  return list.some((x) => x.id === m.id) ? list.map((x) => (x.id === m.id ? { ...m, reactions: m.reactions ?? x.reactions } : x)) : list;
}

/** Add or replace by id, oldest first (the same message can come from our POST and the live event).
 *  For NEW messages only; edits use replace(). */
export function upsert(list: ChatMessage[], m: ChatMessage): ChatMessage[] {
  const i = list.findIndex((x) => x.id === m.id);
  if (i >= 0) return list.map((x) => (x.id === m.id ? { ...m, reactions: m.reactions ?? x.reactions } : x));
  return [...list, m].sort((a, b) => a.id - b.id);
}

/** more: there are older ones on the server. seen: the newest id a fetched page brought (0 = none yet). A message I sent
 *  or a live push can be newer, with others missed before it, so only `seen` says where a hole could start. */
export type Shown = { list: ChatMessage[]; more: boolean; seen: number };
export const lastId = (list: ChatMessage[]) => list[list.length - 1]?.id ?? 0;

/** The newest page put into what is on screen, after a (re)connect or a send. Missed more than one page: start again
 *  from the newest page (scrolling up loads the rest), so there is never a hidden hole in the middle. */
export function catchUp(now: Shown, page: ChatPage): Shown {
  const seen = Math.max(now.seen, lastId(page.messages));
  const hole = page.has_more && page.messages.length > 0 && page.messages[0].id > now.seen;
  if (!now.list.length || hole) return { list: page.messages, more: page.has_more, seen };
  return { list: page.messages.reduce(upsert, now.list), more: now.more, seen };
}
