// Small helpers of the office TV (no React, so the unit tests load them: tests/screen.test.mjs).

/** "HH:MM" (24-hour) of a moment in the office time zone. */
export function hhmm(d: Date, timeZone: string): string {
  return new Intl.DateTimeFormat('en-GB', { timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(d);
}

/** Is "HH:MM" t between from and to (to not included; may pass midnight)? The same time twice: never. */
export function between(t: string, from: string, to: string): boolean {
  if (from === to) return false;
  return from < to ? t >= from && t < to : t >= from || t < to;
}

/** "3 h 10 min" / "12 min" / "–" (unknown). */
export function minutes(m: number | null | undefined): string {
  if (m == null) return '–';
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`;
}

/** "▲ 31%" from now and before; null when there is nothing to compare (before = 0). */
export function change(now: number, before: number): { text: string; up: boolean } | null {
  if (!before) return null;
  const pct = Math.round((100 * (now - before)) / before);
  return { text: `${pct >= 0 ? '▲' : '▼'} ${Math.abs(pct)}%`, up: pct >= 0 };
}

/** The next page after `current` in `pages` (the first when current is gone or not set). */
export function nextPage<T>(pages: T[], current: T | null): T | null {
  if (!pages.length) return null;
  const at = current !== null && pages.includes(current) ? pages.indexOf(current) : -1;
  return pages[(at + 1) % pages.length];
}
