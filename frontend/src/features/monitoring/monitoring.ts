'use client';
// Employee Monitoring in the portal (backend: app/services/monitoring_service.py).
// One live connection per visible tab (GET /api/v1/monitoring/stream, Server-Sent Events) for people who may see
// monitoring. The monitoring server pushes to our API the moment an alert, a laptop state or an unlock request
// changes; the API passes a "changed" note down this stream at once, and each part of the page reloads what it
// shows. The note carries no data (each part reloads only what this person may see).
// Pages also reload every `refresh_seconds` (sent by the server on connect), in case a note was missed.
import { useEffect, useRef, useSyncExternalStore } from 'react';
import { api } from '@/shared/lib/api';

export type MonitorState = 'WORKING' | 'BREAK' | 'MEETING' | 'LOCKED' | 'OFF_DUTY' | 'NO_DEVICE';
type LiveDevice = { device_id: number; hostname: string; state: MonitorState; online: boolean; last_seen_at: string | null; last_screenshot_at: string | null };
export type LivePerson = { employee_id: string; name: string; department: string | null; status: MonitorState; online: boolean; devices: LiveDevice[] };
export type UnlockRequest = {
  id: number; employee_id: string; name: string; department: string | null; hostname: string;
  closed_at: string; reopened_at: string; working_gap_min: number; kind?: string | null; message?: string | null; may_decide?: boolean; reason_code: string; reason_text: string | null;
  requested_at: string; escalated: boolean; decision: 'approved' | 'rejected' | null; decided_at: string | null; comment: string | null;
};
export type MonitorAlert = { id: number; type: string; created_at: string; resolved_at: string | null; employee_id: string | null; name: string | null; data: Record<string, unknown> };
export type DayReport = {
  employee_id: string; name?: string; date?: string; worked_min: number; active_min: number; idle_min: number;
  productive_min: number; neutral_min: number; unproductive_min: number; productive_pct: number | null;
  unaccounted_min: number; lock_count: number; screenshot_count: number;
  top_apps?: { name: string; minutes: number }[]; top_sites?: { name: string; minutes: number }[];
};

/** What changed: `live` (a laptop's state), `unlock` (an unlock request), `alerts`, `bell` (a notification for someone). */
export type Change = 'live' | 'unlock' | 'alerts' | 'bell';

export const MONITOR_PERMS = ['monitoring.view', 'monitoring.approve'];
export const FALLBACK_REFRESH_SECONDS = 60; // until the server says its own value (config/monitoring_link.ini)

type Source = { readyState?: number; close(): void; addEventListener(type: string, fn: (e: { data: string }) => void): void };
type Env = { open: (url: string) => Source; setTimeout: (fn: () => void, ms: number) => unknown; clearTimeout: (t: unknown) => void };
const CLOSED = 2; // EventSource.CLOSED: the browser gave up (an answer that was not 200, e.g. 502 during a deploy)
const RETRY_MS = { first: 2_000, most: 60_000 };

/** The shared connection. Exported for tests; the page uses the hooks below. */
export function createMonitorStream(env: Env, url = '/api/v1/monitoring/stream') {
  const listeners = new Set<(c: Change) => void>();
  let source: Source | null = null;
  let visible = true;
  let refresh = FALLBACK_REFRESH_SECONDS;
  let wait = RETRY_MS.first;
  let retry: unknown = null;
  let greeted = false; // a hello came before: another one means changes may have been missed

  const all = () => (['live', 'unlock', 'alerts', 'bell'] as Change[]).forEach((c) => [...listeners].forEach((fn) => fn(c)));
  const stop = () => {
    if (retry !== null) { env.clearTimeout(retry); retry = null; }
    source?.close();
    source = null;
  };
  const start = () => {
    const mine = env.open(url); // EventSource reconnects by itself after a drop or the server's 30-minute limit...
    source = mine;
    mine.addEventListener('error', () => { // ...but not after a refusal: then we do, waiting longer each time
      if (source !== mine || mine.readyState !== CLOSED) return;
      source = null;
      greeted = true; // what changes until we are back is missed: reload then
      retry = env.setTimeout(() => { retry = null; if (visible && listeners.size > 0 && !source) start(); }, wait);
      wait = Math.min(wait * 2, RETRY_MS.most);
    });
    mine.addEventListener('hello', (e) => {
      wait = RETRY_MS.first;
      if (greeted) all();
      greeted = true;
      try { refresh = Number(JSON.parse(e.data).refresh_seconds) || refresh; } catch { /* keep the old value */ }
    });
    mine.addEventListener('changed', (e) => {
      let what: Change | null = null;
      try { what = JSON.parse(e.data).what; } catch { return; }
      if (what) listeners.forEach((fn) => fn(what as Change));
    });
  };

  return {
    refreshSeconds: () => refresh,
    subscribe(fn: (c: Change) => void) {
      listeners.add(fn);
      if (visible && !source && retry === null) start();
      return () => {
        listeners.delete(fn);
        if (listeners.size === 0) { stop(); greeted = false; }
      };
    },
    /** A hidden tab lets its connection go: over HTTP/1.1 a browser allows six per site, so six open tabs would
     *  stop the whole portal from loading. Back in view it reconnects and everything reloads once. */
    setVisible(v: boolean) {
      if (v === visible) return;
      visible = v;
      if (!v) { stop(); greeted = false; return; }
      if (listeners.size === 0) return;
      if (!source) start();
      all();
    },
  };
}

let stream: ReturnType<typeof createMonitorStream> | null = null;
function theStream() {
  if (!stream) {
    const s = createMonitorStream({
      open: (u) => new EventSource(u, { withCredentials: true }),
      setTimeout: (fn, ms) => window.setTimeout(fn, ms), clearTimeout: (t) => window.clearTimeout(t as number),
    });
    const tell = () => s.setVisible(document.visibilityState === 'visible');
    tell();
    document.addEventListener('visibilitychange', tell);
    stream = s;
  }
  return stream;
}

/** Runs `onChange` the moment one of `kinds` changes, and every refresh_seconds anyway. `enabled` = false
 *  (no permission, area off) opens no connection. */
export function useMonitorChanges(kinds: Change[], onChange: () => void, enabled = true) {
  const fn = useRef(onChange);
  fn.current = onChange;
  const key = kinds.join(',');
  useEffect(() => {
    if (!enabled) return;
    const s = theStream();
    const want = new Set(key.split(','));
    const off = s.subscribe((c) => { if (want.has(c)) fn.current(); });
    let timer = 0;
    const again = () => { timer = window.setTimeout(() => { if (document.visibilityState === 'visible') fn.current(); again(); }, s.refreshSeconds() * 1000); };
    again();
    return () => { off(); window.clearTimeout(timer); };
  }, [key, enabled]);
}

// ----- The menu badge: unlock requests waiting + other open alerts (GET /monitoring/summary) -----
type Summary = { waiting: number | null; alerts: number | null };
/** Exported for tests. null = nothing to show (not allowed, or the monitoring server is down). */
export function createMonitorCount(fetch: () => Promise<Summary>) {
  let value: number | null = null;
  let latest = 0;
  const listeners = new Set<() => void>();
  const set = (v: number | null) => { if (v !== value) { value = v; listeners.forEach((fn) => fn()); } };
  return {
    get: () => value,
    load: () => {
      const mine = ++latest; // only the newest answer counts
      return fetch().then(
        (s) => { if (mine === latest) set((s.waiting ?? 0) + (s.alerts ?? 0)); },
        () => { if (mine === latest) set(null); },
      );
    },
    clear: () => { latest++; set(null); },
    subscribe: (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; },
  };
}

export const monitorCount = createMonitorCount(() => api<Summary>('/monitoring/summary'));
export function useMonitorCount(): number | null {
  return useSyncExternalStore(monitorCount.subscribe, monitorCount.get, () => null);
}

export function stateLabel(s: MonitorState | string): string {
  return ({ WORKING: 'Working', BREAK: 'On a break', MEETING: 'In a meeting', LOCKED: 'Locked', OFF_DUTY: 'Off duty', NO_DEVICE: 'No laptop' } as Record<string, string>)[s] ?? s;
}

/** Why a laptop was locked. `kind` "admin" = locked by hand; an older monitoring server sends no kind. */
export function lockCause(l: { kind?: string | null; message?: string | null; working_gap_min: number }): string {
  if (l.kind === 'admin') return `locked by an admin${l.message ? ` ("${l.message}")` : ''}`;
  return `${minutes(l.working_gap_min)} of working time`;
}

/** An admin opened it with Unlock, whatever happened to the employee's request before (none sent, or rejected). */
export function openedByAdmin(l: { status: string; decision: string | null }): boolean {
  return l.status === 'approved' && l.decision !== 'approved';
}

export function minutes(m: number | null | undefined): string {
  const v = Math.max(0, Math.round(m ?? 0));
  return v >= 60 ? `${Math.floor(v / 60)} h ${v % 60} min` : `${v} min`;
}
