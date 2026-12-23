// Pop-ups for new notifications: which ones to show (the drawing is features/notifications/NoticePopups.tsx).
// - Only ones that came while this tab was open: what was already unread when you logged in stays in the bell.
// - Once per person: several tabs or windows of one browser share which ones were shown (localStorage).
// - At most `max` on screen. Urgent ones beyond that wait for a free place; the others are only counted
//   ("2 more in the bell").
// - Urgent ones stay until closed or settled (read here, in the bell, or by someone else deciding); the others
//   go away by themselves after a few seconds.
import type { Notice } from './api';

/** Someone is waiting for an answer, or monitoring may be off. */
const URGENT = new Set(['monitoring.lock.requested', 'monitoring.lock.escalated', 'monitoring.agent.tampered', 'monitoring.extension.silent']);
export const isUrgent = (n: Pick<Notice, 'kind'>) => URGENT.has(n.kind);

/** The bell's list holds this many (list_mine in notification_service.py): a full list may leave older ones out. */
const LIST_SIZE = 30;
const REMEMBER = 200;

type Shared = { has: (id: number) => boolean; add: (ids: number[]) => void };
export type Popups = { shown: Notice[]; more: number };

export function createPopups(shared: Shared, max: number) {
  let started = false; // the first list only says what was there already
  let floor = 0; // older than the first list could show: never new
  const seen = new Set<number>();
  let open: Notice[] = []; // on screen, then urgent ones waiting for a place
  let counted: number[] = []; // ordinary ones there was no place for

  const get = (): Popups => ({ shown: open.slice(0, max), more: Math.max(0, open.length - max) + counted.length });
  const tidy = () => {
    if (open.length === 0) counted = [];
    return get();
  };

  return {
    get,
    /** The unread notifications (what GET /employee/notifications?unread=1 gives). */
    update(unread: Notice[]): Popups {
      const ids = new Set(unread.map((n) => n.id));
      const oldest = unread.length >= LIST_SIZE ? Math.min(...ids) : 0;
      const still = (id: number) => ids.has(id) || id < oldest; // older than a full list reaches: not known, so kept
      open = open.filter((n) => still(n.id)); // the rest were read or settled meanwhile
      counted = counted.filter(still);
      if (!started) {
        started = true;
        floor = oldest;
        ids.forEach((id) => seen.add(id));
        return tidy();
      }
      // By id, not "newer than the last one": one saved by a slow request can arrive after a newer one
      const fresh = unread.filter((n) => n.id > floor && !seen.has(n.id) && !shared.has(n.id)).sort((a, b) => b.id - a.id);
      ids.forEach((id) => seen.add(id));
      if (fresh.length) {
        shared.add(fresh.map((n) => n.id));
        if (open.length === 0) counted = [];
        // Urgent first (the longest waiting first), then the newest; an urgent one is never pushed out
        const all = [...fresh, ...open].sort((a, b) => Number(isUrgent(b)) - Number(isUrgent(a)) || (isUrgent(a) ? a.id - b.id : b.id - a.id));
        open = all.filter((n, i) => i < max || isUrgent(n));
        counted.push(...all.filter((n, i) => i >= max && !isUrgent(n)).map((n) => n.id));
      }
      return tidy();
    },
    close(id: number): Popups {
      open = open.filter((n) => n.id !== id);
      return tidy();
    },
  };
}

/** Which notifications this browser has shown as pop-ups to this person. */
export function sharedFor(accountId: number): Shared {
  const key = `kjs_popups_${accountId}`;
  const read = (): number[] => {
    try {
      const v: unknown = JSON.parse(localStorage.getItem(key) ?? '[]');
      return Array.isArray(v) ? v.filter((x): x is number => typeof x === 'number') : [];
    } catch { return []; } // private mode, or edited by hand: each tab on its own
  };
  return {
    has: (id) => read().includes(id),
    add: (ids) => { try { localStorage.setItem(key, JSON.stringify([...read(), ...ids].slice(-REMEMBER))); } catch { /* as above */ } },
  };
}

/** A daily summary (summary.morning / summary.evening) and an error alert (system.errors) are several
 *  lines: show all of them, each on its own line.
 *  Any other notification: at most two lines (the bell and the pop-ups stay short). */
export const bodyClass = (n: Pick<Notice, 'kind'>) =>
  n.kind.startsWith('summary.') || n.kind === 'system.errors' ? 'whitespace-pre-line' : 'line-clamp-2';

