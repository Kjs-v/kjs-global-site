// Holidays from a file: what the preview says about each row (HolidayUpload.tsx). The server does the checking
// (backend holiday_import.py); nothing here decides what is saved.

/** One row of POST /admin/holidays/import/preview. text: the date as the file has it. skip: why it won't be added. */
export type HolidayRow = { text: string; day: string | null; name: string; skip: string; past: boolean };

/** The rows that will be added. */
export const goodRows = (rows: HolidayRow[]) =>
  rows.flatMap((r) => (r.day && !r.skip ? [{ day: r.day, name: r.name, past: r.past }] : []));

export function rowStatus(r: HolidayRow): { tone: 'ok' | 'warn' | 'bad' | 'plain'; text: string } {
  if (r.skip === 'Already added') return { tone: 'plain', text: 'Skipped: already added' };
  if (r.skip) return { tone: 'bad', text: `Skipped: ${r.skip.charAt(0).toLowerCase()}${r.skip.slice(1)}` };
  return r.past ? { tone: 'warn', text: 'Ready, but in the past' } : { tone: 'ok', text: 'Ready' };
}

/** "1 holiday", "5 holidays". */
export const holidays = (n: number) => `${n} holiday${n === 1 ? '' : 's'}`;

/** The years of these days, earliest first, each once. */
export const yearsOf = (days: string[]) => [...new Set(days.map((d) => Number(d.slice(0, 4))))].sort((a, b) => a - b);

/** The sample file as a link: the two columns, dates day first. */
export const sampleHref = (year: number) =>
  `data:text/csv;charset=utf-8,${encodeURIComponent(`Date,Name\r\n26/01/${year},Republic Day\r\n15/08/${year},Independence Day\r\n02/10/${year},Gandhi Jayanti\r\n`)}`;
