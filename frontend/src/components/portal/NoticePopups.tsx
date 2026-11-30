'use client';
// New notifications pop up under the header, for everyone. Click = open it (and it is read, as in the bell);
// ✕ = close the pop-up only (it stays in the bell). Which ones, and for how long: lib/notice-popups.ts and
// config/notifications.ini (popup_max, popup_seconds). "Something new" comes from the portal's 30-second check,
// and at once for monitoring (MonitorBell).
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type Me, type Notice } from '@/lib/api';
import { createPopups, isUrgent, sharedFor, type Popups } from '@/lib/notice-popups';
import { pokeUpdates, useUpdates } from '@/lib/updates';

const NONE: Popups = { shown: [], more: 0 };

// One per account for the whole tab: admin and employee pages have separate frames, and moving between them
// must neither forget what is on screen nor start over
let store: ReturnType<typeof createPopups> | null = null;
let storeFor = '';

export default function NoticePopups({ me }: { me: Me }) {
  const max = me.limits?.popup_max ?? 3;
  const seconds = me.limits?.popup_seconds ?? 8;
  const updates = useUpdates(me.id);
  const key = `${me.id}:${max}`;
  if (storeFor !== key) { store = max > 0 ? createPopups(sharedFor(me.id), max) : null; storeFor = key; }
  const [view, setView] = useState<Popups>(() => store?.get() ?? NONE);
  const latest = useRef(0); // only the newest list counts

  // Unread notifications came, or went (read, or settled by someone else): look at the list again
  const changed = updates ? `${updates.notification_last ?? ''}|${updates.notifications}` : null;
  useEffect(() => {
    if (changed === null || !store) return;
    const mine = ++latest.current, s = store;
    api<{ items: Notice[] }>('/employee/notifications?unread=1')
      .then((r) => { if (mine === latest.current && s === store) setView(s.update(r.items)); })
      .catch(() => undefined); // the next change tries again
  }, [changed, key]);

  const close = useCallback((id: number) => { if (store) setView(store.close(id)); }, []);
  const open = (n: Notice) => {
    close(n.id);
    api('/employee/notifications/read', { method: 'POST', body: { ids: [n.id] } }).then(() => pokeUpdates(), () => undefined);
  };

  return (
    // Always on the page, so screen readers announce each new one
    <div aria-live="polite" aria-label="New notifications" className="pointer-events-none fixed inset-x-4 top-14 z-[55] flex flex-col items-end gap-2 sm:inset-x-auto sm:right-4 sm:w-80">
      {view.shown.map((n) => <Popup key={n.id} n={n} seconds={seconds} onClose={close} onOpen={open} />)}
      {view.more > 0 && <p className="pointer-events-auto rounded-full bg-ink px-3 py-1 text-xs font-semibold text-white">{view.more} more in the bell</p>}
    </div>
  );
}

function Popup({ n, seconds, onClose, onOpen }: { n: Notice; seconds: number; onClose: (id: number) => void; onOpen: (n: Notice) => void }) {
  const urgent = isUrgent(n);
  const [held, setHeld] = useState(false); // the mouse or keyboard is on it: it doesn't go away under your hand
  useEffect(() => {
    if (urgent || held) return;
    const t = window.setTimeout(() => onClose(n.id), seconds * 1000);
    return () => window.clearTimeout(t);
  }, [urgent, held, seconds, n.id, onClose]);
  const body = (
    <>
      <p className="text-sm font-semibold text-stone-900">{n.title}</p>
      {n.body && <p className="line-clamp-2 text-xs text-stone-600">{n.body}</p>}
    </>
  );
  return (
    <div
      role={urgent ? 'alert' : 'status'}
      onMouseEnter={() => setHeld(true)} onMouseLeave={() => setHeld(false)} onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}
      className={`pointer-events-auto flex w-full items-start gap-2 rounded-xl border bg-white p-3 shadow-lg animate-in fade-in slide-in-from-top-2 duration-200 motion-reduce:animate-none ${urgent ? 'border-gold' : 'border-stone-200'}`}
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
