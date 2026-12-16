'use client';
// What the screens of Employee Monitoring share: loading that follows live changes, labels and small pieces.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/shared/lib/api';
import { useMonitorChanges, type Change } from './monitoring';
import type { NowState } from './team';

export const NOW_STYLE: Record<NowState, string> = {
  WORKING: 'bg-forest text-white', IN: 'bg-emerald-100 text-emerald-900', BREAK: 'bg-amber-100 text-amber-900', MEETING: 'bg-blue-100 text-blue-800', LOCKED: 'bg-red-800 text-white',
  OUT: 'bg-slate-200 text-slate-700', OFF_DUTY: 'bg-slate-200 text-slate-700', LEAVE: 'bg-sky-100 text-sky-900', UNKNOWN: 'bg-slate-100 text-slate-600',
};
export const ALERT_LABEL: Record<string, string> = {
  'lock.requested': 'Unlock requested', 'lock.escalated': 'Unlock still waiting', 'lock.rejected': 'Unlock rejected',
  'agent.offline': 'Laptop offline', 'agent.tampered': 'Monitoring switched off?', 'crm.sync_failed': 'Attendance link down',
  'extension.silent': 'Browser extension not reporting', 'browser.other': 'Another browser is open',
};
export const LINK_TEXT = {
  stale: 'The monitoring server is not answering. Laptop data below is the last answer; attendance, calls and leads are fresh.',
  down: 'The monitoring server is not answering, so laptop data is missing for now. Attendance, calls and leads below are complete.',
  not_set_up: 'Employee Monitoring is not connected on this server yet. Attendance, calls and leads below are complete.',
};

export const PRINT = '[print-color-adjust:exact] [-webkit-print-color-adjust:exact]'; // else paper has no bar colours
export const TH = 'px-2 py-2 font-semibold';
export const NUM = 'px-2 py-2 text-right';

export type Loaded<T> = { data: T | null; err: unknown; load: () => void };

/** Loads `path` now and whenever one of `kinds` changes. One request at a time, plus one more after it when something
 *  changed meanwhile (many laptops changing at once must not start many). A failed reload keeps what is on screen
 *  (`err` is then set too). Another path starts empty. `merge` may keep parts of the last answer.
 *  `follow` false: loaded once, then only when asked (a big report). */
export function useLive<T>(path: string, kinds: Change[], enabled: boolean, merge?: (before: T | null, next: T) => T, follow = true): Loaded<T> {
  const [got, setGot] = useState<{ path: string; data: T } | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const run = useRef({ path: '', busy: false, again: false });
  const load = useCallback(() => {
    const now = run.current;
    if (now.path === path && now.busy) { now.again = true; return; }
    const mine = { path, busy: true, again: false };
    run.current = mine;
    // eslint-disable-next-line react-hooks/immutability -- on purpose: load() runs itself again once the reply is in; follow-up in docs/tempS.md
    const done = () => { if (run.current === mine) { mine.busy = false; if (mine.again) load(); } };
    api<T>(path).then(
      (data) => {
        if (run.current !== mine) return; // another day was picked meanwhile
        setGot((old) => ({ path, data: merge ? merge(old?.path === path ? old.data : null, data) : data }));
        setErr(null);
        done();
      },
      (e) => { if (run.current === mine) { setErr(e); done(); } },
    );
  }, [path, merge]);
  useEffect(() => {
    setErr(null);
    if (enabled) load();
    return () => { run.current = { path: '', busy: false, again: false }; }; // left: a late answer is ignored
  }, [enabled, load]);
  useMonitorChanges(kinds, load, enabled && follow);
  return { data: got?.path === path ? got.data : null, err, load };
}

export function Productive({ pct }: { pct: number | null }) {
  if (pct === null) return <>-</>;
  return (
    <span className="flex items-center gap-2">
      <span className={`h-2 w-16 overflow-hidden rounded bg-slate-200 ${PRINT}`} aria-hidden><span className="block h-2 bg-forest" style={{ width: `${Math.min(100, Math.max(0, pct))}%` }} /></span>
      {Math.round(pct)}%
    </span>
  );
}
