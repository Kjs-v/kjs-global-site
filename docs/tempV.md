# Session notes (Vineet)

One subheading per task. Moved into the shared docs after the PR merges (see `docs/prompt.md` section 7).

## Excel / CSV preview read on the server; SheetJS removed (10 Dec, branch `feat/sheet-preview-server`)

Why: the deploy after #39/#41 hung at `npm ci` twice. The VPS can't reach cdn.sheetjs.com (wget from a
container timed out after 3 min 49 s; npm downloads took < 0.5 s). `xlsx` was the only package from outside
npm, used only by the in-page Excel/CSV preview. Earlier deploys reused cached packages, so nobody noticed.
Vineet chose to read the sheet on the server (openpyxl, already used by the lead import) over keeping a copy
of the SheetJS file.
1. `GET /api/v1/files/{id}/sheet` -> `{sheets: [{name, rows, cut}]}`; same access as /view (404 otherwise),
   never cached. `services/sheet_preview.py`: file_check first (whole, no zip bomb), openpyxl read_only +
   data_only (values, never formulas), CSV as written (UTF-8 BOM, else cp1252; `,` `;` tab).
2. Cells look like Excel for the common formats: 20-Nov-2026, 14:30, 12.5%, 1,234.50, [h]:mm durations;
   currency symbols and rare custom formats show the plain number. Old .xls: "Download to open".
3. Limits in `config/storage.ini`: preview_max_mb 10, preview_max_rows 1000, preview_max_cols 50,
   preview_max_sheets 20, preview_reads_per_hour 300 (new limiter `sheet_preview_limiter`).
4. Frontend: FilePreview asks the server for the rows; `xlsx` removed from package.json and the lock (only
   that entry changed). New test: every package in the lock comes from registry.npmjs.org.
5. Ran: 23 backend tests without a DB (a small runner; the API tests need the test DB, CI runs them), two
   deliberate breaks caught; frontend tsc, lint (0 errors), npm test 216 pass.
6. Backlog later: Node 24 in the Dockerfile (Firebase packages ask for >= 24.12; warnings only).
7. Review fixes: a small .xlsx can unzip to a lot and openpyxl loads all its texts first, so the parts it reads
   are capped (preview_max_unzipped_mb 30); a CSV line over 200,000 characters is refused; at most
   preview_at_once (2) previews are read at the same time (more: 503 "busy"); type, size and the hourly limit
   are checked from the database row before the file is fetched (file_service.viewable / content); rounding
   half up like Excel; scientific, fraction, scaled and hidden formats show the plain number; a cell far to
   the right still marks the sheet as cut.
8. Second review: the size cap now counts every part of the zip (openpyxl finds parts by the file's own index,
   so names can't be trusted; external links are not loaded); a quick scan of the XML refuses a row with more
   cells than Excel allows (16,384), and only the shown columns are read; a quote-aware CSV scan refuses a row
   with more than 16,384 fields (a quoted field can span lines). "Busy" is shown to the person and is not
   counted against the hourly limit. Cap lowered to 20 MB.
