'use client';
// The bell: unread notifications only. Opening one marks it read and it leaves the list at once;
// "Mark all read" empties what is shown. The count comes from the portal's 30-second check (shared/lib/updates.ts); the list
// is fetched when you open the bell, and again when the count changes while it is open.
// Admins have a second list, Team activity: copies of what employees are notified about. It has its own list and
// number, so it never hides what waits for them (the red number is theirs only), and no pop-ups.
// A new @mention makes the bell shake every bell_shake_seconds until it is opened (features/notifications/useMentionAttention.ts).
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/shared/lib/api';
import { type Notice } from '@/features/notifications/api';
import { bodyClass } from '@/features/notifications/notice-popups';
import { mentionsSeen, useMentionsWaiting } from '@/features/notifications/useMentionAttention';
import { pokeUpdates, useOnUpdate, useUpdates, type Updates } from '@/shared/lib/updates';
import { fmtIST } from '@/shared/ui/ui';

const without = (set: Set<number>, ids: number[]) => { const x = new Set(set); ids.forEach((i) => x.delete(i)); return x; };
const mineOf = (u: Updates) => u.notifications;
const teamOf = (u: Updates) => u.notifications_team ?? 0;

/** One of the bell's lists: what it shows, its number, and marking as read. */
function useNotices(meId: number, team: boolean, showing: boolean) {
  const updates = useUpdates(meId);
  const countOf = team ? teamOf : mineOf;
  const [items, setItems] = useState<Notice[] | null>(null);
  const [hidden, setHidden] = useState<Set<number>>(new Set()); // opened here: kept out of the list
  const [pending, setPending] = useState<Set<number>>(new Set()); // opened here, the server's count doesn't know yet
  const [cleared, setCleared] = useState(false); // all of it was marked read, the server's count doesn't know yet
  const [err, setErr] = useState('');
  const latest = useRef(0); // only the newest list answer counts (CodeRabbit on #76)
  const pendingNow = useRef(pending); // the latest `pending`, for answers that arrive later
  pendingNow.current = pending;
  const sent = useRef<Set<number>>(new Set()); // read saved on the server; waiting for a fresh count

  // A list asked for after a read leaves that notification out by itself, so it also clears `hidden`
  const load = useCallback(() => {
    const mine = ++latest.current;
    api<{ unread: number; items: Notice[] }>(`/employee/notifications?unread=1${team ? '&team=1' : ''}`)
      // A read still being saved may be in this answer: it stays hidden until the server has it
      .then((r) => { if (mine === latest.current) { setItems(r.items); setHidden(new Set(pendingNow.current)); } })
      .catch(() => undefined);
  }, [team]);
  useEffect(() => { if (showing) load(); }, [showing, load]);
  const seen = useRef(false); // the list was fetched at least once: keep it fresh when the count moves
  if (items !== null) seen.current = true;
  useOnUpdate(meId, countOf, () => { if (seen.current) load(); });

  const shown = (items ?? []).filter((n) => !hidden.has(n.id));
  // Only reads the server's count doesn't include yet are taken off it
  const unread = cleared ? 0 : Math.max(0, (updates ? countOf(updates) : 0) - pending.size);

  /** Marks these read: they leave the list and the count at once. Once the server has them and the count is
   *  fresh, they stop being subtracted. If it fails they come back, and the panel says so. */
  function markRead(ids: number[], body: { ids: number[] } | { team: true; up_to: number } = { ids }) {
    latest.current++; // a list asked for before this read could still contain them: ignore it
    setErr('');
    setHidden((h) => new Set([...h, ...ids]));
    setPending((p) => new Set([...p, ...ids]));
    if ('up_to' in body) setCleared(true);
    api('/employee/notifications/read', { method: 'POST', body })
      .then(() => { ids.forEach((i) => sent.current.add(i)); return pokeUpdates(); })
      // Stop subtracting only once a fresh count is in; if this check failed, the next one does it (below)
      .then((fresh) => { if (fresh) { setCleared(false); setPending((p) => without(p, ids)); ids.forEach((i) => sent.current.delete(i)); } }, () => {
        setCleared(false);
        setHidden((h) => without(h, ids));
        setPending((p) => without(p, ids));
        setErr('Could not mark them as read. Please try again.');
      });
  }
  // A fresh count arrived (any check): reads already saved on the server are in it now
  useEffect(() => {
    if (!updates || sent.current.size === 0) return;
    const done = [...sent.current];
    sent.current.clear();
    setCleared(false);
    setPending((p) => without(p, done));
  }, [updates]);
  return { loaded: items !== null, shown, unread, err, markRead };
}

/** A short shake now and then while a mention waits (0 = never): '' = still. The animation is .bell-shake in
 *  globals.css, which "reduce motion" switches off. A new value restarts it (the key of the icon): at once when a
 *  mention comes, then every few seconds. */
function useShake(waiting: number, everySeconds: number): string {
  const [n, setN] = useState(0);
  const on = waiting > 0 && everySeconds > 0;
  useEffect(() => {
    if (!on) return;
    const t = window.setInterval(() => setN((x) => x + 1), everySeconds * 1000);
    return () => window.clearInterval(t);
  }, [on, everySeconds]);
  return on ? `${waiting}-${n}` : '';
}

export default function Bell({ meId, admin, shakeSeconds = 15 }: { meId: number; admin: boolean; shakeSeconds?: number }) {
  const [open, setOpen] = useState(false);
  const shake = useShake(useMentionsWaiting(), shakeSeconds);
  const [tab, setTab] = useState<'mine' | 'team'>('mine');
  const mine = useNotices(meId, false, open && tab === 'mine');
  const team = useNotices(meId, true, open && tab === 'team');
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, []);

  const list = admin && tab === 'team' ? team : mine;
  // Mine: only what is on screen, so a request beyond the list's 30 is never marked unseen. Team activity can be
  // hundreds: all of it, up to the newest one on screen (what came meanwhile stays).
  const readAll = () => {
    const ids = list.shown.map((n) => n.id);
    list.markRead(ids, list === team ? { team: true, up_to: Math.max(...ids) } : { ids });
  };
  const readOne = (n: Notice) => { setOpen(false); list.markRead([n.id]); };
  const toggle = () => { if (!open) { setTab('mine'); mentionsSeen(); } setOpen(!open); }; // what waits for you first

  return (
    <div ref={box} className="relative">
      <button onClick={toggle} aria-label={`Notifications, ${mine.unread} unread`} className="relative rounded-full p-2 hover:bg-slate-100 newlook:grid newlook:h-9 newlook:w-9 newlook:place-items-center newlook:rounded-[10px] newlook:border newlook:border-portal-line newlook:p-0 newlook:text-portal-text newlook:hover:bg-portal-bg">
        <svg key={shake || 'still'} width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true" className={shake ? 'bell-shake' : undefined}>
          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" /><path d="M13.7 21a2 2 0 0 1-3.4 0" />
        </svg>
        {mine.unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 min-w-[18px] rounded-full bg-red-600 px-1 text-center text-[11px] font-bold text-white">
            {mine.unread > 99 ? '99+' : mine.unread}
          </span>
        )}
      </button>
      {open && (
        <div className="fixed inset-x-4 top-12 z-50 flex max-h-[calc(100dvh-4rem)] newlook:max-sm:top-16 newlook:max-sm:max-h-[calc(100dvh-5rem)] flex-col overflow-hidden rounded-xl border bg-white shadow-xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-80">{/* phone: pinned inside the screen (XB-29) */}
          <div className="flex items-center justify-between border-b px-3 py-2">
            <span className="text-sm font-semibold">Notifications</span>
            {list.shown.length > 0 && <button onClick={readAll} className="text-xs underline">Mark all read</button>}
          </div>
          {admin && (
            <div className="flex border-b text-sm" role="group" aria-label="Show">
              {([['mine', 'For you', mine.unread], ['team', 'Team activity', team.unread]] as const).map(([k, label, n]) => (
                <button key={k} aria-pressed={tab === k} onClick={() => setTab(k)}
                  className={`-mb-px flex-1 border-b-2 px-2 py-2 font-semibold ${tab === k ? 'border-forest text-forest' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>
                  {label}{n > 0 && <span className="ml-1 text-xs tabular-nums">({n > 99 ? '99+' : n})</span>}
                </button>
              ))}
            </div>
          )}
          {list.err && <p role="alert" className="border-b bg-red-50 px-3 py-2 text-xs text-red-700">{list.err}</p>}
          <div className="min-h-0 flex-1 overflow-y-auto sm:max-h-96">
            {list.loaded && list.shown.length === 0 && <p className="p-4 text-sm text-slate-500">{list === team ? 'No new team activity.' : "You're all caught up."}</p>}
            {list.shown.map((n) => (
              <Link key={n.id} href={n.link || '#'} onClick={() => readOne(n)} className="block border-b px-3 py-2 text-sm hover:bg-slate-50">
                <p className="font-semibold">{n.title}</p>
                {n.body && <p className={`${bodyClass(n)} text-xs text-slate-500`}>{n.body}</p>}
                <p className="text-[11px] text-slate-400">{fmtIST(n.created_at)}</p>
              </Link>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
