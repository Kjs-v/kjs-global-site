'use client';
// Shows an uploaded file inside the page, so staff can read it without downloading (order boards PR 2).
// The bytes come from /files/{id}/view: our own API, staff only, never cached, never a storage link.
//   PDF            the browser's own PDF viewer (in a frame)
//   images         a plain <img>
//   CSV, Excel     a table drawn by React (cell text can never run as code). Read here in the browser, never
//                  on our server: read-excel-file (.xlsx) or our small CSV reader (shared/lib/preview.ts).
//                  Old .xls: Download.
//   Word .docx     mammoth turns it into HTML, shown in a frame with scripts and links switched off
//   text           as plain text
//   anything else  "Download to open" (old .doc, zip)
// read-excel-file and mammoth load only when someone opens such a file.
import { useEffect, useState } from 'react';
import type { StoredFile } from '@/shared/lib/api';
import { colName, csvSheets, excelSheets, ExcelNumber, previewKind, safeLinks, SHEET_LIMITS, type Sheet, viewUrl } from '@/shared/lib/preview';

const MAX_READ = 10 * 1024 * 1024; // bigger files: Download (reading them could freeze the tab)

type Loaded = { sheets: Sheet[] } | { html: string } | { text: string };

export default function FilePreview({ file }: { file: StoredFile }) {
  const kind = previewKind(file);
  const [data, setData] = useState<Loaded | null>(null);
  const [err, setErr] = useState('');
  const [sheet, setSheet] = useState(0);
  const parsed = kind === 'sheet' || kind === 'word' || kind === 'text';

  useEffect(() => {
    setData(null);
    setErr('');
    setSheet(0);
    if (!parsed) return;
    if (file.size > MAX_READ) return setErr('This file is too big to show here. Download it to open it.');
    let stale = false;
    (async () => {
      const r = await fetch(viewUrl(file.id), { credentials: 'same-origin' });
      if (!r.ok) throw new Error(String(r.status));
      const buf = await r.arrayBuffer();
      if (kind === 'text') return { text: new TextDecoder().decode(buf) };
      if (kind === 'word') {
        const mammoth = await import('mammoth');
        return { html: safeLinks((await mammoth.convertToHtml({ arrayBuffer: buf })).value) };
      }
      if (file.name.toLowerCase().endsWith('.csv')) return { sheets: csvSheets(buf) };
      // The version without workers: our Content-Security-Policy doesn't allow the blob: workers the default
      // one starts. Numbers come as the exact text in the file (ExcelNumber), so long IDs keep every digit.
      const { default: readExcelFile } = await import('read-excel-file/universal-single-thread');
      const sheets = await readExcelFile(buf, { parseNumber: (text) => new ExcelNumber(text) });
      return { sheets: excelSheets(sheets) };
    })()
      .then((d) => { if (!stale) setData(d); })
      .catch(() => { if (!stale) setErr("This file couldn't be shown. Download it to open it."); });
    return () => { stale = true; };
  }, [file.id, file.name, file.size, kind, parsed]);

  if (kind === 'none') return <Fallback text="This type of file can't be shown here." />;
  if (err) return <Fallback text={err} />;
  // Phones (Android) and some browsers can't show a PDF inside a page: they would download it instead
  if (kind === 'pdf' && typeof navigator !== 'undefined' && navigator.pdfViewerEnabled === false)
    return <Fallback text="This browser can't show PDFs inside the page. Use Download to open it." />;
  if (kind === 'pdf') return <iframe src={viewUrl(file.id)} title={file.name} className="h-full min-h-[60vh] w-full rounded border bg-white" />;
  if (kind === 'image') {
    // eslint-disable-next-line @next/next/no-img-element -- a private file from our API, not a site picture
    return <img src={viewUrl(file.id)} alt={file.name} className="mx-auto max-h-full max-w-full object-contain" />;
  }
  if (!data) return <p className="p-6 text-sm text-slate-500">Opening {file.name}…</p>;
  if ('text' in data) return <pre className="h-full overflow-auto whitespace-pre-wrap break-words rounded border bg-white p-4 text-sm">{data.text}</pre>;
  if ('html' in data) {
    // sandbox="": no scripts, no forms, no new windows, and it isn't treated as our site. Links open
    // nowhere: <base target="_blank"> sends them to a new window, which the sandbox blocks.
    return <iframe sandbox="" srcDoc={wordPage(data.html)} title={file.name} className="h-full min-h-[60vh] w-full rounded border bg-white" />;
  }
  const s = data.sheets[sheet];
  return (
    <div className="flex h-full min-h-0 flex-col gap-2">
      {data.sheets.length > 1 && (
        <div role="tablist" aria-label="Sheets" className="flex flex-wrap gap-1">
          {data.sheets.map((x, i) => (
            <button key={x.name} role="tab" aria-selected={i === sheet} onClick={() => setSheet(i)}
              className={`rounded px-2 py-1 text-xs font-semibold ${i === sheet ? 'bg-ink text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200'}`}>
              {x.name}
            </button>
          ))}
        </div>
      )}
      {s.cut && s.rows.length > 0 && <p className="text-xs text-amber-700">Showing the first {SHEET_LIMITS.rows} rows and {SHEET_LIMITS.cols} columns. Download for the whole sheet.</p>}
      {/* Read in the browser without Excel's number formats; read-excel-file turns a formula error into an empty cell */}
      {!file.name.toLowerCase().endsWith('.csv') && s.rows.length > 0 && (
        <p className="text-xs text-slate-500">Numbers show without Excel&apos;s formatting (12.5% as 0.125), and formula errors such as #N/A show as empty cells. Download for the exact look.</p>
      )}
      {s.rows.length === 0 ? <p className="text-sm text-slate-500">{s.cut ? `The first ${SHEET_LIMITS.rows} rows are empty. Download it to see the rest.` : 'This sheet is empty.'}</p> : (
        <div className="min-h-0 flex-1 overflow-auto rounded border bg-white">
          <table className="border-collapse text-xs">
            <thead className="sticky top-0 bg-slate-100">
              <tr>
                <th className="border px-2 py-1 text-slate-400" />
                {Array.from({ length: Math.max(...s.rows.map((r) => r.length)) }, (_, c) => (
                  <th key={c} className="border px-2 py-1 font-semibold text-slate-500">{colName(c)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {s.rows.map((r, i) => (
                <tr key={i} className="odd:bg-white even:bg-slate-50">
                  <td className="border px-2 py-1 text-right text-slate-400">{i + 1}</td>
                  {r.map((c, j) => <td key={j} className="whitespace-nowrap border px-2 py-1">{c}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Fallback({ text }: { text: string }) {
  return <p className="rounded border border-dashed p-6 text-center text-sm text-slate-500">{text}</p>;
}

/** The Word file's HTML inside a small readable page. */
function wordPage(body: string): string {
  return `<!doctype html><html><head><meta charset="utf-8"><base target="_blank"><style>
    body{font:14px/1.6 system-ui,sans-serif;color:#111714;margin:24px;max-width:800px}
    table{border-collapse:collapse;margin:12px 0} td,th{border:1px solid #cbd5e1;padding:4px 8px;vertical-align:top}
    img{max-width:100%;height:auto} h1,h2,h3{line-height:1.25}
  </style></head><body>${body || '<p><em>This document is empty.</em></p>'}</body></html>`;
}
