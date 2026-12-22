'use client';
// The portal's one "anything new?" check (GET /employee/updates). Every UPDATE_EVERY_MS while the tab is in
// front, and at once when you come back to the tab or after your own action (pokeUpdates()). It returns
// counters only: unread notifications, things waiting for approval, unread chat messages, new leads. Each part
// of the page (bell, sidebar badges, approvals, chat, lead lists) reloads itself only when ITS number changed,
// so nothing reloads every 30 s and a half-typed form is never disturbed.
// One check per tab, shared by everything on the page (not one timer per component). Updates show 0-30 s
// late; server push over the live connection makes them instant later (next task).
// A tab you don't look at checks too, but only every hidden_check_seconds (config/notifications.ini, 0 = never),
// so a mention can reach you in another window. After "not logged in" (401) it stops until you look again.
// A hidden tab's answers go ONLY to the mention watcher (subscribeAny / useAnyUpdates): the lists, badges and
// pages of a tab you don't look at never reload in the background; they catch up when you come back.
import { useEffect, useRef, useSyncExternalStore } from 'react';
import { api } from '@/shared/lib/api';

export type Updates = {
  notifications: number;
  notifications_team?: number | null; // an admin's copies (Team activity); null = not an admin
  notification_last?: number | null; // the newest unread one (pop-ups)
  leave_waiting?: number; // leave requests waiting for my yes or no (as a manager, or HR); part of approvals too
  approvals: number | null; // null = nothing for you to approve
  has_boards?: boolean | null; // on, owns or manages an order board (the menu link); null = the area is off for you
  chat: number | null; // null = Chat switched off for you
  chat_last: number | null; // the newest message in my chats (muted too): the chat page catches up when it moves
  // New leads you can see (badges), and `changed`: when any lead last changed or got a note (lists reload on
  // it, since one lead leaving "new" while another arrives keeps every count the same). null = no leads.view
  leads: { all: number; koko: number; internal: number; changed: string | null } | null;
};

export const UPDATE_EVERY_MS = 30_000;

type Env = {
  fetch: () => Promise<Updates>;
  isVisible: () => boolean;
  setInterval: (fn: () => void, ms: number) => unknown;
  clearInterval: (t: unknown) => void;
  now?: () => number;
};

/** The shared check. Exported for tests; the page uses the hooks below. */
export function createUpdatesStore(env: Env, every = UPDATE_EVERY_MS) {
  let value: Updates | null = null;
  let timer: unknown = null;
  let latest = 0;
  let hiddenEvery = 0; // ms between checks while the tab is hidden; 0 = it never checks
  let lastAsked = -Infinity;
  let signedOut = false; // the last check said 401: a hidden tab waits until you come back
  const now = env.now ?? Date.now;
  const listeners = new Set<() => void>();
  let any: Updates | null = null; // the newest answer, hidden checks included (the mention watcher only)
  const anyListeners = new Set<() => void>();

  const setAny = (next: Updates | null) => {
    if (JSON.stringify(next) === JSON.stringify(any)) return;
    any = next;
    anyListeners.forEach((fn) => fn());
  };
  const set = (next: Updates | null) => {
    setAny(next);
    if (JSON.stringify(next) === JSON.stringify(value)) return; // same numbers: nobody reloads
    value = next;
    listeners.forEach((fn) => fn());
  };

  /** Asks now. Only the newest answer counts (a slow older one can't put an old number back). Resolves to true
   *  when this answer's numbers are now the current ones; false when it failed or a newer one took over. */
  function check(hidden = false): Promise<boolean> {
    const mine = ++latest;
    lastAsked = now();
    return env.fetch().then(
      (r) => { signedOut = false; if (mine !== latest) return false; if (hidden) setAny(r); else set(r); return true; },
      (e: unknown) => { // a failed check changes nothing
        if ((e as { status?: number } | null)?.status === 401) signedOut = true;
        return false;
      },
    );
  }

  // Hidden: half a tick of slack, so 60 s means every second 30-second tick, not every third
  const tick = () => {
    if (env.isVisible()) check();
    else if (hiddenEvery > 0 && !signedOut && now() - lastAsked >= hiddenEvery - every / 2) check(true);
  };

  const store = {
    get: () => value,
    getAny: () => any,
    check: () => check(),
    /** Coming back to the tab: ask at once instead of waiting for the next tick. */
    onVisible: () => { if (env.isVisible()) check(); },
    /** How often a hidden tab checks, in ms (0 = never). */
    setHiddenEvery: (ms: number) => { hiddenEvery = Math.max(0, ms); },
    /** Another account (log out / log in): forget the old numbers. */
    reset: () => { latest++; set(null); },
    /** Hears every answer, hidden-tab checks too (the mention watcher). Keeps the timer going like subscribe. */
    subscribeAny(fn: () => void) {
      anyListeners.add(fn);
      const stop = store.subscribe(() => {});
      return () => { anyListeners.delete(fn); stop(); };
    },
    subscribe(fn: () => void) {
      listeners.add(fn);
      if (listeners.size === 1) {
        check();
        timer = env.setInterval(tick, every);
      }
      return () => {
        listeners.delete(fn);
        if (listeners.size === 0 && timer !== null) {
          env.clearInterval(timer);
          timer = null;
        }
      };
    },
  };
  return store;
}

// ----- The one store of this tab -----
let store: ReturnType<typeof createUpdatesStore> | null = null;
let storeFor: number | null = null; // the account the numbers belong to

function theStore() {
  if (!store) {
    store = createUpdatesStore({
      fetch: () => api<Updates>('/employee/updates'),
      isVisible: () => document.visibilityState === 'visible',
      setInterval: (fn, ms) => window.setInterval(fn, ms),
      clearInterval: (t) => window.clearInterval(t as number),
    });
    document.addEventListener('visibilitychange', () => store?.onVisible());
  }
  return store;
}

/** Check now, e.g. right after you approved someone or read a chat, so your own badges update at once.
 *  Resolves to true when fresh numbers are in (false: the check failed or was overtaken). */
export function pokeUpdates(): Promise<boolean> {
  return store?.check() ?? Promise.resolve(false);
}

/** hidden_check_seconds from /auth/me: how often a tab you don't look at checks (0 = never). */
export function setHiddenCheck(seconds: number) {
  theStore().setHiddenEvery(seconds * 1000);
}

/** The latest counters for this account (null until the first answer). */
export function useUpdates(accountId: number): Updates | null {
  const s = theStore();
  // Another account on this tab: drop the old numbers and ask again (after drawing, never during it)
  useEffect(() => {
    if (storeFor === accountId) return;
    const first = storeFor === null; // first account of this tab: subscribe() is already asking, nothing to forget
    storeFor = accountId;
    if (first) return;
    s.reset();
    s.check();
  }, [accountId, s]);
  const v = useSyncExternalStore(s.subscribe, s.get, () => null);
  return storeFor === accountId ? v : null;
}

/** Like useUpdates, but also hears the checks a hidden tab makes (only the mention watcher should use this). */
export function useAnyUpdates(accountId: number): Updates | null {
  const s = theStore();
  useUpdates(accountId); // the account switch (and the timer) as for everyone else
  const v = useSyncExternalStore(s.subscribeAny, s.getAny, () => null);
  return storeFor === accountId ? v : null;
}

/** Runs `onChange` when the picked number changes (not on the first answer: the page has just loaded it). */
export function useOnUpdate<T>(accountId: number, pick: (u: Updates) => T, onChange: () => void) {
  const u = useUpdates(accountId);
  const key = u ? JSON.stringify(pick(u)) : null;
  const prev = useRef<string | null>(null);
  const fn = useRef(onChange);
  fn.current = onChange;
  useEffect(() => {
    if (key === null) return;
    if (prev.current !== null && prev.current !== key) fn.current();
    prev.current = key;
  }, [key]);
}
