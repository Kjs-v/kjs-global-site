// A mention gets attention: which new @mentions ring (the chime, the shaking bell, the blinking tab title).
// The drawing and the sound are in useMentionAttention.ts; the settings in config/notifications.ini.
// - Only mentions (chat.mention, ticket.mention) that came while this tab was open: what was already unread when
//   you logged in stays in the bell, quietly (the first list is only a starting point, as for the pop-ups).
// - Not one from a chat you muted (`quiet`): it stays in the bell, but no chime and no shaking bell.
// - The chime once per person: several tabs or windows of one browser share which ones rang (localStorage).
//   Only a tab that can play sound claims one (canRing): a tab never clicked can't, so it leaves the chime to one
//   that can. If no tab can (none clicked since it opened), there is no chime; the bell and the title still work.
// - "Waiting" (the bell shakes, the title blinks) until you open the bell, or the mention is read somewhere else.
import type { Notice } from './api';

/** The bell's list holds this many (list_mine in notification_service.py): a full list may leave older ones out. */
const LIST_SIZE = 30;
const REMEMBER = 200;

export const isMention = (n: Pick<Notice, 'kind'>) => n.kind.endsWith('.mention');

type Rung = { claim: (id: number) => boolean };
export type Attention = { ring: boolean; waiting: number };

export function createAttention(rung: Rung) {
  let started = false;
  let floor = 0; // older than the first list could show: never new
  const seen = new Set<number>();
  let waiting = new Set<number>();

  return {
    /** The unread notifications (what GET /employee/notifications?unread=1 gives). */
    update(unread: Notice[], canRing = true): Attention {
      const ids = new Set(unread.map((n) => n.id));
      const oldest = unread.length >= LIST_SIZE ? Math.min(...ids) : 0;
      // Read here, in another tab, or on another computer: it no longer waits
      waiting = new Set([...waiting].filter((id) => ids.has(id) || id < oldest));
      if (!started) {
        started = true;
        floor = oldest;
        ids.forEach((id) => seen.add(id));
        return { ring: false, waiting: waiting.size };
      }
      const fresh = unread.filter((n) => n.id > floor && !seen.has(n.id) && isMention(n) && !n.quiet);
      ids.forEach((id) => seen.add(id));
      fresh.forEach((n) => waiting.add(n.id));
      // Every tab claims each one; only the first tab to claim it rings (filter, not some: claim them all)
      const ring = canRing && fresh.filter((n) => rung.claim(n.id)).length > 0;
      return { ring, waiting: waiting.size };
    },
    /** The bell was opened: you have seen them, nothing waits any more. */
    opened(): Attention {
      waiting = new Set();
      return { ring: false, waiting: 0 };
    },
  };
}

/** Which mentions already rang in this browser for this person. Without localStorage each tab is on its own. */
export function rungFor(accountId: number): Rung {
  const key = `kjs_rung_${accountId}`;
  const read = (): number[] => {
    try {
      const v: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
      return Array.isArray(v) ? v.filter((x): x is number => typeof x === 'number') : [];
    } catch { return []; }
  };
  return {
    claim(id) {
      const had = read();
      if (had.includes(id)) return false;
      try { localStorage.setItem(key, JSON.stringify([...had, id].slice(-REMEMBER))); } catch { /* as above */ }
      return true;
    },
  };
}

/** Tab title while a mention waits and you look elsewhere: blinks between this and the page's own title. */
export const mentionTitle = (waiting: number) => `(${waiting}) You were mentioned`;
