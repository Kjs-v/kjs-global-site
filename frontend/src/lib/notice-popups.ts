// Pop-ups for new notifications: which ones to show (the drawing is components/portal/NoticePopups.tsx).
// - Only ones that came while this tab was open: what was already unread when you logged in stays in the bell.
// - Once per person: several tabs or windows of one browser share the newest number shown (localStorage).
// - At most `max` on screen; the rest are counted ("2 more in the bell").
// - Urgent ones stay until closed or settled (read here, in the bell, or by someone else deciding); the others
//   go away by themselves after `seconds`.
import type { Notice } from './api';

/** Someone is waiting for an answer, or monitoring may be off. */
const URGENT = new Set(['monitoring.lock.requested', 'monitoring.lock.escalated', 'monitoring.agent.tampered']);
export const isUrgent = (n: Pick<Notice, 'kind'>) => URGENT.has(n.kind);

type Shared = { get: () => number; set: (id: number) => void };
export type Popups = { shown: Notice[]; more: number };

export function createPopups(shared: Shared, max: number) {
  let from: number | null = null; // null = not started: the first list only sets where "new" begins
  let shown: Notice[] = [];
  let more = 0;

  return {
    get: (): Popups => ({ shown, more }),
    /** The unread notifications, newest first (what GET /employee/notifications?unread=1 gives). */
    update(unread: Notice[]): Popups {
      const still = new Set(unread.map((n) => n.id));
      shown = shown.filter((n) => still.has(n.id)); // read or settled meanwhile
      const newest = unread.reduce((m, n) => Math.max(m, n.id), 0);
      if (from === null) {
        from = Math.max(newest, shared.get());
        return this.get();
      }
      const after = Math.max(from, shared.get()); // another tab may have shown some already
      const fresh = unread.filter((n) => n.id > after).sort((a, b) => b.id - a.id);
      from = Math.max(from, newest);
      if (fresh.length) {
        shared.set(Math.max(shared.get(), newest));
        // Urgent ones first, then the newest; an urgent one on screen is never pushed out by an ordinary one
        const all = [...fresh, ...shown].sort((a, b) => Number(isUrgent(b)) - Number(isUrgent(a)) || b.id - a.id);
        shown = all.slice(0, max);
        more += all.length - shown.length;
      }
      if (shown.length === 0) more = 0;
      return this.get();
    },
    close(id: number): Popups {
      shown = shown.filter((n) => n.id !== id);
      if (shown.length === 0) more = 0;
      return this.get();
    },
  };
}

/** The newest notification this browser has shown as a pop-up to this person. */
export function sharedFor(accountId: number): Shared {
  const key = `kjs_popup_last_${accountId}`;
  return {
    get: () => { try { return Number(localStorage.getItem(key)) || 0; } catch { return 0; } },
    set: (id) => { try { localStorage.setItem(key, String(id)); } catch { /* private mode: each tab on its own */ } },
  };
}
