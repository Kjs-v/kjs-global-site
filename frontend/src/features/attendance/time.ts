// Date maths for the attendance screens: plain functions, no React, so they can be tested on their own.
import { addDays, todayIST } from '@/shared/ui/ui';
import type { Today } from './api';

export type YearMonth = { year: number; month: number }; // month is 1-12

/** Moves `delta` months forward (or back when negative), crossing into the next or previous year when needed. */
export function shiftMonth({ year, month }: YearMonth, delta: number): YearMonth {
  const index = year * 12 + (month - 1) + delta;
  return { year: Math.floor(index / 12), month: (((index % 12) + 12) % 12) + 1 };
}

export function getMondayIST(isoDate?: string) {
  const base = isoDate || todayIST();
  const [y, m, d] = base.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  const dayOfWeek = dt.getUTCDay(); // 0 is Sun, 1 is Mon...
  const diffToMonday = dayOfWeek === 0 ? -6 : 1 - dayOfWeek;
  return addDays(base, diffToMonday);
}

// Week range string: "05-Jan-2026 - 11-Jan-2026"
export function weekRangeLabel(weekStart: string) {
  const [y, m, d] = weekStart.split('-').map(Number);
  const sDate = new Date(Date.UTC(y, m - 1, d));
  const eDate = new Date(Date.UTC(y, m - 1, d + 6));
  const fmt = (dt: Date) =>
    `${String(dt.getUTCDate()).padStart(2, '0')}-${dt.toLocaleString('en-US', { month: 'short', timeZone: 'UTC' })}-${dt.getUTCFullYear()}`;
  return `${fmt(sDate)} - ${fmt(eDate)}`;
}

// Live elapsed time for today if checked in: updates every second (e.g. "00:45:20 Hrs")
export function elapsedToday(todayData: Today | null, isCheckedIn: boolean, now = new Date()) {
  if (!isCheckedIn || !todayData) return null;
  let latestIn = todayData.check_in;
  if (todayData.punches && todayData.punches.length > 0) {
    const ins = todayData.punches.filter((p) => p.type === 'in');
    if (ins.length > 0) latestIn = ins[ins.length - 1].time;
  }
  if (!latestIn) return null;

  const parts = latestIn.split(':');
  const inH = Number(parts[0]) || 0;
  const inM = Number(parts[1]) || 0;
  const istParts = now
    .toLocaleTimeString('en-US', { timeZone: 'Asia/Kolkata', hour12: false })
    .split(':');
  const curH = Number(istParts[0]) || 0;
  const curM = Number(istParts[1]) || 0;
  const curS = Number(istParts[2]) || 0;

  const totalCheckInSec = inH * 3600 + inM * 60;
  const totalCurSec = curH * 3600 + curM * 60 + curS;
  const activeSec = Math.max(0, totalCurSec - totalCheckInSec);

  // Sum completed punches if multiple sessions exist
  let priorSec = 0;
  if (todayData.punches && todayData.punches.length > 1) {
    let tempIn: number | null = null;
    for (const p of todayData.punches) {
      const [pH, pM] = p.time.split(':').map(Number);
      const pSec = (pH || 0) * 3600 + (pM || 0) * 60;
      if (p.type === 'in') {
        tempIn = pSec;
      } else if (p.type === 'out' && tempIn !== null) {
        priorSec += Math.max(0, pSec - tempIn);
        tempIn = null;
      }
    }
  }

  const totalSec = priorSec + activeSec;
  const elapsedH = Math.floor(totalSec / 3600);
  const elapsedM = Math.floor((totalSec % 3600) / 60);
  const elapsedS = totalSec % 60;
  return `${String(elapsedH).padStart(2, '0')}:${String(elapsedM).padStart(2, '0')}:${String(elapsedS).padStart(2, '0')} Hrs`;
}

/** Formats 24h "09:00" to "09:00 AM" */
export function format12h(timeStr: string) {
  const [hStr, mStr] = timeStr.split(':');
  let h = parseInt(hStr, 10);
  const ampm = h >= 12 ? 'PM' : 'AM';
  h = h % 12 || 12;
  return `${String(h).padStart(2, '0')}:${mStr} ${ampm}`;
}

/** Formats float hours 6.5 -> "06:30" */
export function formatHoursHM(h: number) {
  const totalMin = Math.round(h * 60);
  const hrs = Math.floor(totalMin / 60);
  const mins = totalMin % 60;
  return `${String(hrs).padStart(2, '0')}:${String(mins).padStart(2, '0')}`;
}

export function round2(n: number) {
  return Math.round(n * 100) / 100;
}
