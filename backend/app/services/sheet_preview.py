"""Excel / CSV files shown as a table in the page (the in-page preview, shared/ui/FilePreview.tsx).

Read here on our server with openpyxl, so the browser needs no spreadsheet library (SheetJS came from its
own website, which our server can't reach: every deploy hung at `npm ci`). The browser gets plain text
cells and draws them as a table, so a cell can never run as code.

Safety: the file must pass `file_check` first (whole, no zip bomb, not password-protected); only cell values
are read, never formulas (`data_only`); openpyxl reads Excel's XML through defusedxml (installed, so it uses
it by itself). At most preview_max_rows rows, preview_max_cols columns and preview_max_sheets sheets
(`config/storage.ini`), MAX_CELL characters per cell.

Cells look the way Excel shows them for the common formats: dates 20-Nov-2026 (the Indian way), times 14:30,
percent 12.5%, thousands separators and fixed decimals 1,234.50. Currency symbols and rarer custom formats
show the plain number. CSV cells stay exactly as written (no "1-2" turning into a date).
"""

import csv
import io
import re
from datetime import date, datetime, time, timedelta
from itertools import islice
from pathlib import Path

from openpyxl import load_workbook

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.services import file_check

MAX_CELL = 500  # characters kept from one cell (a cell can hold 32,767)
LOOK_AHEAD = 50  # rows read past the limit, only to tell whether the sheet goes on
SHEET_TYPES = ("xlsx", "csv")

_QUOTED = re.compile(r'"[^"]*"|\\.|\[[^\]]*\]')  # "text", \x and [colour] / [$₹-4009] parts of a format


def _ext(name: str) -> str:
    return name.lower().rsplit(".", 1)[-1] if "." in name else ""


def _number(value: float | int, fmt: str) -> str:
    """A number the way its Excel format shows it, for the common formats; else the plain number."""
    section = _QUOTED.sub("", (fmt or "General").split(";")[0])  # the format for positive numbers
    if section.strip().lower() in ("", "general", "@"):
        return _plain(value)
    whole, _, frac = section.partition(".")
    decimals = len(re.match(r"[0#?]*", frac).group()) if frac else 0
    if "%" in section:
        return f"{value * 100:.{decimals}f}%"
    if not re.search(r"[0#?]", section):
        return _plain(value)  # a format with no digits in it (only text): show the value
    return f"{value:,.{decimals}f}" if "," in whole else f"{value:.{decimals}f}"


def _plain(value: float | int) -> str:
    """9876543210.0 -> 9876543210 (a phone typed as a number), 0.1 + 0.2 -> 0.3 (no float noise)."""
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(value, ".15g")
    return str(value)


def _cell(value, fmt: str = "General") -> str:
    """One Excel cell as the text a person would see."""
    if value is None:
        return ""
    if isinstance(value, bool):  # before numbers: True is an int in Python
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        if value.time() == time(0, 0):
            return value.strftime("%d-%b-%Y")
        return value.strftime("%d-%b-%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d-%b-%Y")
    if isinstance(value, time):
        return value.strftime("%H:%M:%S" if value.second else "%H:%M")
    if isinstance(value, timedelta):  # a duration format such as [h]:mm
        minutes = int(value.total_seconds() // 60)
        return f"{minutes // 60}:{minutes % 60:02d}"
    if isinstance(value, (int, float)):
        return _number(value, fmt)
    return str(value).strip()[:MAX_CELL]


def _trim(row: list[str]) -> list[str]:
    """Empty cells at the end of a row are dropped (Excel pads rows with formatted empty cells)."""
    end = len(row)
    while end and not row[end - 1]:
        end -= 1
    return row[:end]


def _rows(rows, max_rows: int, max_cols: int) -> tuple[list[list[str]], bool]:
    """Up to max_rows rows of up to max_cols cells. Second value: True = there was more (rows or columns).
    Empty rows at the end of the sheet are dropped; empty rows inside it stay (they are part of the table).
    Past the limit, up to LOOK_AHEAD more rows are looked at (never kept) to tell whether the sheet goes on."""
    rows = iter(rows)
    out: list[list[str]] = []
    cut = False
    for row in rows:
        if len(out) == max_rows:
            cut = cut or any(row) or any(any(r) for r in islice(rows, LOOK_AHEAD))
            break
        cells = _trim(row)
        if len(cells) > max_cols:
            cut, cells = True, cells[:max_cols]
        out.append(cells)
    while out and not out[-1]:
        out.pop()
    return out, cut


def _xlsx(data: bytes, max_rows: int, max_cols: int, max_sheets: int) -> list[dict]:
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)  # values, never formulas
    try:
        sheets = []
        for ws in wb.worksheets[:max_sheets]:
            # A few extra rows and one extra column are read, only to know the sheet goes on ("cut")
            raw = (
                [_cell(c.value, getattr(c, "number_format", "General")) for c in row]
                for row in ws.iter_rows(max_row=max_rows + 1 + LOOK_AHEAD, max_col=max_cols + 1)
            )
            rows, cut = _rows(raw, max_rows, max_cols)
            sheets.append({"name": ws.title, "rows": rows, "cut": cut})
        return sheets
    finally:
        wb.close()  # read_only keeps the file open until closed


def _csv(data: bytes, max_rows: int, max_cols: int) -> list[dict]:
    try:
        text = data.decode("utf-8-sig")  # ₹ and Hindi; Excel's "CSV UTF-8" starts with a BOM
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")  # Excel's plain "CSV" on Windows
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")  # some Excel setups use ";"
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows, cut = _rows(([c.strip()[:MAX_CELL] for c in row] for row in reader), max_rows, max_cols)
    return [{"name": "Sheet1", "rows": rows, "cut": cut}]


def read(name: str, data: Path | bytes) -> dict:
    """{"sheets": [{"name", "rows": [[text]], "cut"}]} for an .xlsx or .csv file. Blocking: run in a thread."""
    s = cfg().storage  # read once: every limit and message below uses the same values
    ext = _ext(name)
    if ext == "xls":
        raise AppError(422, "file_type", "Old Excel files (.xls) can't be shown here. Download it to open it.")
    if ext not in SHEET_TYPES:
        raise AppError(422, "file_type", "Only Excel (.xlsx) and CSV files are shown as a table.")
    size = data.stat().st_size if isinstance(data, Path) else len(data)
    if size > s.preview_max_mb * 1024 * 1024:
        raise AppError(413, "too_big", "This file is too big to show here. Download it to open it.")
    if isinstance(data, Path):
        data = data.read_bytes()
    if not data or not file_check.is_valid(ext, data):
        raise AppError(422, "file_broken", "This file looks damaged, so it can't be shown. Download it to open it.")
    try:
        if ext == "xlsx":
            sheets = _xlsx(data, s.preview_max_rows, s.preview_max_cols, s.preview_max_sheets)
        else:
            sheets = _csv(data, s.preview_max_rows, s.preview_max_cols)
    except AppError:
        raise
    except Exception as e:  # noqa: BLE001 - openpyxl and csv raise many kinds of error for a bad file
        raise AppError(422, "bad_file", "This file couldn't be shown. Download it to open it.") from e
    return {"sheets": sheets}
