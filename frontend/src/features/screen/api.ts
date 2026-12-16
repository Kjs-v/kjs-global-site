// The office TV screen (/screen): its answers from /api/v1/screen and the calls the TV makes.
// The TV has no account: a connected TV sends its own key (an httpOnly cookie the browser keeps).
import { api, ApiFailure } from '@/shared/lib/api';

export type PageKey = 'today' | 'sales' | 'support';

export type ScreenConfig = {
  name: string | null;
  version: number;
  pages: Record<PageKey, boolean>;
  rotate_seconds: number;
  popups: { pc_locked: boolean; p1: boolean; site_down: boolean };
  popup_seconds: number;
  panel: { show: boolean; details: boolean; breaks: boolean };
  refresh_seconds: number;
  popup_check_seconds: number;
  count_up_ms: number;
  night_from: string;
  night_to: string;
  reload_at: string;
  timezone: string;
};

export type LeadsTile = {
  today: number;
  yesterday: number;
  days: string[];
  per_day: number[];
  this_week: number;
  last_week_same_days: number;
};

export type TicketTile = {
  open: number;
  late: number;
  due_today: number;
  closed_today: number;
  new_today: number;
  reply_on_time?: number | null;
};

export type TodayData = {
  people: {
    staff: number;
    in: number;
    on_leave: number;
    not_in_yet: number;
    absent: number;
    on_break: number | null;
    longest_break_minutes: number | null;
    shift_start: string;
  } | null;
  leads: LeadsTile;
  tickets: TicketTile | null;
  website: { visitors_today: number } | null;
  tasks: { due_today: number; overdue: number };
  monitoring: null;
};

export type NameCount = { name: string; count: number };

export type SalesData = {
  leads: LeadsTile;
  waiting: { count: number; oldest_minutes: number | null };
  month: { count: number; running: number[]; days_in_month: number; on_pace_for: number; target: number | null };
  won: { count: number; target: number | null };
  funnel: NameCount[];
  sources: NameCount[];
  countries: NameCount[];
  follow_ups: { due_today: number; missed: number } | null;
};

export type SupportData =
  | { off: true }
  | {
      off: false;
      tickets: TicketTile;
      days: string[];
      opened: number[];
      closed: number[];
      on_time_days: number;
      reply_on_time: number | null;
      solved_on_time: number | null;
      by_severity: { name: string; count: number; p1: boolean }[];
      soon_hours: number;
      soon: { count: number; next: string | null; minutes: number | null };
      oldest: { number: string; days: number } | null;
    };

export type Status = 'available' | 'busy' | 'break' | 'offline';

export type Working = {
  show: boolean;
  count: number;
  people: {
    id: number;
    name: string;
    initials: string;
    status: Status;
    status_label: string;
    ticket: { number: string; title: string | null; status: string } | null;
  }[];
};

export type Popup = { id: number; kind: 'pc_locked' | 'p1' | 'site_down' | 'site_up'; title: string; text: string; at: string };
export type Popups = { last_id: number; popup_seconds?: number; popups: Popup[] };

/** The TV is not connected (no key, or it was switched off): show a pairing code. */
export function notConnected(err: unknown): boolean {
  return err instanceof ApiFailure && err.status === 401;
}

export const screenApi = {
  config: () => api<ScreenConfig>('/screen/config'),
  today: () => api<TodayData>('/screen/today'),
  sales: () => api<SalesData>('/screen/sales'),
  support: () => api<SupportData>('/screen/support'),
  working: () => api<Working>('/screen/working'),
  popups: (after: number | null) => api<Popups>(after === null ? '/screen/popups' : `/screen/popups?after=${after}`),
  // Asking for a code is harmless to repeat (a new code replaces the old one on screen)
  pairStart: () => api<{ code: string; expires_at: string }>('/screen/pair/start', { method: 'POST', safeToRepeat: true }),
  pairStatus: () => api<{ status: 'waiting' | 'expired' | 'ready' }>('/screen/pair/status'),
};

// ---------- Super admin > Manage dashboard (screen.manage) ----------

export type ScreenSettings = {
  version: number;
  pages: Record<PageKey, boolean>;
  rotate_seconds: number;
  popups: { pc_locked: boolean; p1: boolean; site_down: boolean };
  popup_seconds: number;
  panel: { show: boolean; details: boolean; breaks: boolean };
  targets: { leads_month: number; orders_month: number; reply_on_time: number; solved_on_time: number };
};

export type ScreenPerson = { id: number; name: string; department: string | null; show: boolean; show_work: boolean };
export type ScreenPeople = { departments: string[]; people: ScreenPerson[] };

export type TvDevice = {
  id: number;
  name: string;
  connected: boolean;
  created_at: string;
  last_seen_at: string | null;
  switched_off_at: string | null;
};

export const manageApi = {
  settings: () => api<ScreenSettings>('/screen/settings'),
  saveSettings: (s: ScreenSettings) => api<ScreenSettings>('/screen/settings', { method: 'PUT', body: s }),
  people: () => api<ScreenPeople>('/screen/people'),
  savePeople: (people: { user_id: number; show: boolean; show_work: boolean }[]) =>
    api<ScreenPeople>('/screen/people', { method: 'PUT', body: { people } }),
  devices: () => api<TvDevice[]>('/screen/devices'),
  connect: (code: string, name: string) => api<TvDevice>('/screen/devices', { method: 'POST', body: { code, name } }),
  switchOff: (id: number) => api<TvDevice>(`/screen/devices/${id}/off`, { method: 'POST' }),
};
