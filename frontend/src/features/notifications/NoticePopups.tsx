'use client';
// New notifications pop up at the bottom right, for everyone. Click = open it (and it is read, as in the bell);
// ✕ = close the pop-up only (it stays in the bell). Which ones, and for how long: features/notifications/notice-popups.ts and
// config/notifications.ini (popup_max, popup_seconds). "Something new" comes from the portal's 30-second check,
// and at once for monitoring (MonitorBell). Only the tab you look at shows them.
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type Me } from '@/shared/lib/api';
import { type Notice } from './api';
import { bodyClass, createPopups, isUrgent, sharedFor, type Popups } from './notice-popups';
import { accountEpoch } from '@/shared/lib/portal-session';
import { pokeUpdates, useUpdates } from '@/shared/lib/updates';

const NONE: Popups = { shown: [], more: 0 };
const RETRY_MS = 10_000; // a list that could not be loaded is asked for again

// One per login for the whole tab: admin and employee pages have separate frames, and moving between them must
// neither forget what is on screen nor start over. Logging out and in again does start over (accountEpoch).
let store: ReturnType<typeof createPopups> | null = null;
let storeFor = '';

function useTabVisible() {
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    const look = () => setVisible(document.visibilityState === 'visible');
    look();
    document.addEventListener('visibilitychange', look);
    return () => document.removeEventListener('visibilitychange', look);
  }, []);
  return visible;
}

export default function NoticePopups({ me }: { me: Me }) {
  const max = me.limits?.popup_max ?? 3;
  const seconds = me.limits?.popup_seconds ?? 8;
  const updates = useUpdates(me.id);
  const visible = useTabVisible();
  const key = `${me.id}:${accountEpoch()}:${max}`;
  const [view, setView] = useState<Popups>(() => (storeFor === key && store ? store.get() : NONE));
  const [again, setAgain] = useState(0);
  const latest = useRef(0); // only the newest list counts

  // Another account, another login, or another popup_max: start clean
  useEffect(() => {
    if (storeFor !== key) { store = max > 0 ? createPopups(sharedFor(me.id), max) : null; storeFor = key; }
    setView(store?.get() ?? NONE);
  }, [key, max, me.id]);

  // Unread notifications came, or went (read, or settled by someone else): look at the list again
  const changed = updates ? `${updates.notification_last ?? ''}|${updates.notifications}` : null;
  useEffect(() => {
    if (changed === null || !visible || !store || storeFor !== key) return;
    const mine = ++latest.current, s = store;
    let timer = 0;
    api<{ items: Notice[] }>('/employee/notifications?unread=1').then(
      (r) => { if (mine === latest.current && s === store) setView(s.update(r.items)); },
      () => { if (mine === latest.current) timer = window.setTimeout(() => setAgain((n) => n + 1), RETRY_MS); },
    );
    return () => window.clearTimeout(timer);
  }, [changed, key, visible, again]);

  const close = useCallback((id: number) => {
    setView((v) => (store ? store.close(id) : { ...v, shown: v.shown.filter((n) => n.id !== id) }));
  }, []);
  const open = (n: Notice) => {
    close(n.id);
    api('/employee/notifications/read', { method: 'POST', body: { ids: [n.id] } }).then(() => pokeUpdates(), () => undefined);
  };

  return (
    // Always on the page, so screen readers announce each new one. Above the toasts (Toast.tsx, bottom right).
    <div aria-live="polite" aria-label="New notifications" className="pointer-events-none fixed inset-x-4 bottom-20 z-[35] flex flex-col items-end gap-2 sm:inset-x-auto sm:right-6 sm:w-80">
      {view.shown.map((n) => <Popup key={n.id} n={n} seconds={seconds} paused={!visible} onClose={close} onOpen={open} />)}
      {view.more > 0 && <p className="rounded-full bg-ink px-3 py-1 text-xs font-semibold text-white">{view.more} more in the bell</p>}
    </div>
  );
}

function Popup({ n, seconds, paused, onClose, onOpen }: { n: Notice; seconds: number; paused: boolean; onClose: (id: number) => void; onOpen: (n: Notice) => void }) {
  const urgent = isUrgent(n);
  // The mouse or the keyboard is on it: it doesn't go away under your hand
  const [mouse, setMouse] = useState(false);
  const [focus, setFocus] = useState(false);
  const stay = urgent || mouse || focus || paused;
  useEffect(() => {
    if (stay) return;
    const t = window.setTimeout(() => onClose(n.id), seconds * 1000);
    return () => window.clearTimeout(t);
  }, [stay, seconds, n.id, onClose]);
  const body = (
    <>
      <p className="text-sm font-semibold text-stone-900">{n.title}</p>
      {n.body && <p className={`${bodyClass(n)} text-xs text-stone-600`}>{n.body}</p>}
    </>
  );
  return (
    <div
      role={urgent ? 'alert' : 'status'}
      onMouseEnter={() => setMouse(true)} onMouseLeave={() => setMouse(false)} onFocus={() => setFocus(true)} onBlur={() => setFocus(false)}
      className={`pointer-events-auto flex w-full items-start gap-2 rounded-xl border bg-white p-3 shadow-lg animate-in fade-in slide-in-from-bottom-2 duration-200 motion-reduce:animate-none ${urgent ? 'border-gold' : 'border-stone-200'}`}
    >
      <div className="min-w-0 flex-1">
        {n.link
          ? <Link href={n.link} onClick={() => onOpen(n)} className="block hover:underline">{body}</Link>
          : <button type="button" onClick={() => onOpen(n)} className="block text-left">{body}</button>}
      </div>
      <button type="button" onClick={() => onClose(n.id)} aria-label={`Close: ${n.title}`} className="rounded p-2 text-stone-500 hover:bg-stone-100 hover:text-stone-800">
        <span aria-hidden>✕</span>
      </button>
    </div>
  );
}
