// Small helpers for the in-page file preview (shared/ui/FilePreview.tsx), kept here so the
// unit tests (tests/forms.test.mjs) can check them.

export type PreviewKind = 'pdf' | 'image' | 'text' | 'sheet' | 'word' | 'none';

/** How a file is shown in the page. By the extension checked at upload; 'none' = Download only. */
export function previewKind(f: { name: string; content_type: string }): PreviewKind {
  const ext = f.name.includes('.') ? f.name.split('.').pop()!.toLowerCase() : '';
  if (f.content_type === 'application/pdf') return 'pdf';
  if (f.content_type.startsWith('image/')) return 'image';
  if (ext === 'csv' || ext === 'xlsx') return 'sheet'; // old .xls can't be read in the browser: Download
  if (ext === 'docx') return 'word'; // old .doc can't be read in the browser: Download
  if (ext === 'txt') return 'text';
  return 'none';
}

/** Excel-style column letters: 0 -> A, 25 -> Z, 26 -> AA, 701 -> ZZ, 702 -> AAA. */
export function colName(i: number): string {
  let s = '';
  for (let n = i + 1; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s;
  return s;
}

/** Word files can hold any link, even `javascript:`. The preview frame can't run scripts anyway; as a
 *  second guard, every link that isn't a plain web or email address, or a jump inside the document
 *  (footnotes, contents: "#..."), loses its address (the text stays). */
export function safeLinks(html: string): string {
  return html.replace(/\shref="([^"]*)"/gi, (whole, url: string) =>
    /^(https?:\/\/|mailto:|#[\w-]+$)/i.test(url) ? whole : '');
}

export const viewUrl =(id: number) => `/api/v1/files/${id}/view`;
export const downloadUrl = (id: number) => `/api/v1/files/${id}/download`;

// ---------- Excel and CSV files as a table ----------
// Read in the browser (never on our server: a crafted file can only slow the viewer's own tab). Excel files
// with read-excel-file (FilePreview.tsx), CSV files with parseCsv below. Cells become plain text, so they can
// never run as code. Excel's number formats are not applied: 12.5% shows as 0.125 (Download for the exact look).

export const SHEET_LIMITS = { rows: 1000, cols: 50, sheets: 20, cell: 500 };
export type Sheet = { name: string; rows: string[][]; cut: boolean };

/** A number from an Excel file, kept as the exact text in the file (a long ID typed as a number keeps every
 *  digit; a JavaScript number keeps only about 15). */
export class ExcelNumber {
  constructor(readonly text: string) {}
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const two = (n: number) => String(n).padStart(2, '0');

/** One Excel cell as the text a person would see. Dates come as UTC (read them as UTC, or India shows 05:30);
 *  a time alone comes as Excel's day 0: a day in 1899, or 1 Jan 1904 in old Mac files (the 1904 date system).
 *  Times are rounded to the second (a file from another program can store 14:29:59.9997 for 14:30). */
export function cellText(v: unknown): string {
  if (v === null || v === undefined) return '';
  if (typeof v === 'boolean') return v ? 'TRUE' : 'FALSE';
  if (v instanceof Date) {
    if (Number.isNaN(v.getTime())) return '';
    const DAY = 86_400_000;
    const ms = v.getTime();
    // Excel's day 0, decided before rounding (23:59:59.6 alone must stay a time, not become the next day). A real
    // date of 1 Jan 1904 with a time also looks like this and shows only its time: one rare day, accepted.
    const dayZero = v.getUTCFullYear() === 1899 || (v.getUTCFullYear() === 1904 && v.getUTCMonth() === 0 && v.getUTCDate() === 1 && ms % DAY !== 0);
    const t = new Date(dayZero ? (Math.round((((ms % DAY) + DAY) % DAY) / 1000) * 1000) % DAY : Math.round(ms / 1000) * 1000);
    const time = `${two(t.getUTCHours())}:${two(t.getUTCMinutes())}${t.getUTCSeconds() ? `:${two(t.getUTCSeconds())}` : ''}`;
    if (dayZero) return time;
    const hasTime = t.getUTCHours() || t.getUTCMinutes() || t.getUTCSeconds();
    const day = `${two(t.getUTCDate())}-${MONTHS[t.getUTCMonth()]}-${t.getUTCFullYear()}`;
    return hasTime ? `${day} ${time}` : day;
  }
  if (v instanceof ExcelNumber) return numberText(v.text);
  return String(v).trim().slice(0, SHEET_LIMITS.cell);
}

/** A number as stored in the file. Whole numbers stay exactly as written; a fraction with float noise
 *  (0.30000000000000004, saved by some programs) is shown to 15 digits, as Excel does (0.3). */
export function numberText(text: string): string {
  const t = text.trim();
  if (/^-?\d+$/.test(t)) return t;
  const n = Number(t);
  if (!Number.isFinite(n)) return t.slice(0, SHEET_LIMITS.cell);
  return String(Number(n.toPrecision(15)));
}

/** Up to SHEET_LIMITS rows and columns; cut = there was more. Empty cells at a row's end and empty rows at
 *  the end of the sheet are dropped; empty rows inside it stay (they are part of the table). */
export function limitRows(rows: string[][], limits = SHEET_LIMITS): { rows: string[][]; cut: boolean } {
  const trim = (r: string[]) => {
    let end = r.length;
    while (end && !r[end - 1]) end--;
    return r.slice(0, end);
  };
  let cut = false;
  const out: string[][] = [];
  for (let i = 0; i < rows.length; i++) {
    const r = trim(rows[i]);
    if (i === limits.rows) {
      cut = r.length > 0 || rows.slice(i + 1).some((x) => x.some(Boolean));
      break;
    }
    if (r.length > limits.cols) cut = true;
    out.push(trim(r.slice(0, limits.cols)));
  }
  while (out.length && !out[out.length - 1].length) out.pop();
  return { rows: out, cut };
}

/** read-excel-file's sheets as our sheets: at most SHEET_LIMITS.sheets, cells as text. */
export function excelSheets(sheets: { sheet: string; data: unknown[][] }[], limits = SHEET_LIMITS): Sheet[] {
  return sheets.slice(0, limits.sheets).map((s) => ({ name: s.sheet, ...limitRows(s.data.map((r) => r.map(cellText)), limits) }));
}

/** A CSV file's bytes as text: UTF-8 (₹, Hindi; a BOM is dropped), UTF-16 when it starts with its mark
 *  (Excel's "Unicode Text"), else Excel's Windows "CSV" encoding. */
export function decodeCsv(buf: ArrayBuffer | Uint8Array): string {
  const b = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  if (b[0] === 0xff && b[1] === 0xfe) return new TextDecoder('utf-16le').decode(b);
  if (b[0] === 0xfe && b[1] === 0xff) return new TextDecoder('utf-16be').decode(b);
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(buf);
  } catch {
    return new TextDecoder('windows-1252').decode(buf);
  }
}

/** The separator a CSV uses: the most common of , ; and tab in its first line (outside quotes); else a comma.
 *  A quote only opens at the start of a cell, as in parseCsv (so 2" in a header is just an inch mark). */
export function csvDelimiter(text: string): string {
  const counts: Record<string, number> = { ',': 0, ';': 0, '\t': 0 };
  let quoted = false;
  let cell = '';
  const line = text.slice(0, 4096);
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quoted) {
      if (ch === '"' && line[i + 1] === '"') i++;
      else if (ch === '"') quoted = false;
    } else if (ch === '"' && !cell.trim()) {
      quoted = true;
    } else if (ch === '\n' || ch === '\r') {
      break;
    } else if (ch in counts) {
      counts[ch]++;
      cell = '';
    } else {
      cell += ch;
    }
  }
  const best = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
  return best[1] > 0 ? best[0] : ',';
}

/** CSV text as rows of cells, exactly as written (no "1-2" turning into a date), trimmed. Quotes: a quoted
 *  cell can hold the separator, line breaks and "" (one quote). \r\n and \n both end a row. */
export function parseCsv(text: string, delimiter = csvDelimiter(text)): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let quoted = false;
  const endCell = () => { row.push(cell.trim().slice(0, SHEET_LIMITS.cell)); cell = ''; };
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch !== '"') cell += ch;
      else if (text[i + 1] === '"') { cell += '"'; i++; }
      else quoted = false;
    } else if (ch === '"' && !cell.trim()) {
      quoted = true;
    } else if (ch === delimiter) {
      endCell();
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      endCell();
      rows.push(row);
      row = [];
    } else {
      cell += ch;
    }
  }
  if (cell || row.length) { endCell(); rows.push(row); }
  return rows.map((r) => (r.length === 1 && r[0] === '' ? [] : r));
}

/** A CSV file as our one sheet. */
export function csvSheets(buf: ArrayBuffer | Uint8Array, limits = SHEET_LIMITS): Sheet[] {
  const text = decodeCsv(buf);
  return [{ name: 'Sheet1', ...limitRows(parseCsv(text), limits) }];
}
