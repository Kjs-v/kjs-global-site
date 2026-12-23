// The Break button (attendance page). Breaks are saved on the server; work hours don't change.
import type { Me } from '@/shared/lib/api';

/** May this person START a break? Unlike other areas, an answer without `breaks` (an older server) = no:
 *  a button that saves nothing would leave the laptop tracked during the break. */
export function canStartBreak(me: Pick<Me, 'modules'>): boolean {
  return me.modules?.breaks === true;
}

/** My breaks on one day (GET /attendance/breaks). ended_at null = on it now. */
export type BreakDay = {
  breaks: { started_at: string; ended_at: string | null; minutes: number }[];
  total_minutes: number;
};

/** "5:07" since the break started, "1:05:07" over an hour. A computer clock behind the server's gives "0:00". */
export function breakClock(since: string, nowMs: number): string {
  const sec = Math.max(0, Math.floor((nowMs - new Date(since).getTime()) / 1000));
  if (!Number.isFinite(sec)) return '0:00';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = String(sec % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
}
