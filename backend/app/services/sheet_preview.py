"""Excel / CSV files shown as a table in the page (the in-page preview, shared/ui/FilePreview.tsx).

Read here on our server with openpyxl, so the browser needs no spreadsheet library (SheetJS came from its
own website, which our server can't reach: every deploy hung at `npm ci`). The browser gets plain text
cells and draws them as a table, so a cell can never run as code.

Safety (a small upload must never use up the server's memory or time):
- `check()` refuses wrong types and files over preview_max_mb from the database row, before the file is
  fetched from storage.
- The file must pass `file_check` (whole, no zip bomb, not password-protected).
- xlsx: openpyxl loads ALL of a workbook's texts and styles before the first row, and builds a whole row
  before cutting it, so the parts it reads (unzipped) may total at most preview_max_unzipped_mb.
- csv: a line longer than MAX_LINE characters is refused (the csv module builds a whole row first).
- Only cell values are read, never formulas (`data_only`); openpyxl reads Excel's XML through defusedxml.
- At most preview_at_once previews are read at the same time; more get "busy, try again".
- Limits: `config/storage.ini`; MAX_CELL characters per cell.

Cells look the way Excel shows them for the common formats: dates 20-Nov-2026 (the Indian way), times 14:30,
percent 12.5%, thousands separators and fixed decimals 1,234.50 (rounded like Excel: half up). Currency
symbols, scientific (1.2E+03), fractions, scaled (#,##0,,) and hidden (;;;) formats show the plain number.
CSV cells stay exactly as written (no "1-2" turning into a date).
"""

import csv
import io
import re
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import islice
from pathlib import Path

from openpyxl import load_workbook

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.services import file_check

MAX_CELL = 500  # characters kept from one cell (a cell can hold 32,767)
MAX_LINE = 200_000  # characters in one CSV line (50 columns x 500 characters is 25,000)
LOOK_AHEAD = 50  # rows read past the limit, only to tell whether the sheet goes on
SHEET_TYPES = ("xlsx", "csv")
# The parts of an .xlsx openpyxl reads: every text, the styles, the workbook and the sheets
READ_PARTS = re.compile(r"xl/(sharedStrings\.xml|styles\.xml|workbook\.xml|worksheets/[^/]+\.xml)$")

_QUOTED = re.compile(r'"[^"]*"|\\.|\[[^\]]*\]')  # "text", \x and [colour] / [$₹-4009] parts of a format
_running = 0  # previews being read right now (one server process; see slot())


def _ext(name: str) -> str:
    return name.lower().rsplit(".", 1)[-1] if "." in name else ""


def check(name: str, size: int) -> None:
    """Cheap checks from the file's row, before its bytes are fetched: the type and the size."""
    ext = _ext(name)
    if ext == "xls":
        raise AppError(422, "file_type", "Old Excel files (.xls) can't be shown here. Download it to open it.")
    if ext not in SHEET_TYPES:
        raise AppError(422, "file_type", "Only Excel (.xlsx) and CSV files are shown as a table.")
    if size > cfg().storage.preview_max_mb * 1024 * 1024:
        raise AppError(413, "too_big", "This file is too big to show here. Download it to open it.")


@contextmanager
def slot():
    """One of the preview_at_once places to read a file; none free: 503 "busy" (no queue: a queue would let
    slow files pile up and hold the server's memory)."""
    global _running
    if _running >= cfg().storage.preview_at_once:
        raise AppError(503, "busy", "Many files are being opened right now. Please try again in a moment.")
    _running += 1
    try:
        yield
    finally:
        _running -= 1


def _number(value: float | int, fmt: str) -> str:
    """A number the way its Excel format shows it, for the common formats; else the plain number."""
    sections = (fmt or "General").split(";")
    section = _QUOTED.sub("", sections[0])  # the format for positive numbers
    if fmt and len(sections) > 1 and not any(_QUOTED.sub("", x).strip() for x in sections):
        return _plain(value)  # ";;;" hides the cell in Excel; we show the value rather than guess
    if section.strip().lower() in ("", "general", "@") or not re.search(r"[0#?]", section):
        return _plain(value)  # no digits in the format (only text): show the value
    if re.search(r"[eE][+-]|/", section) or re.search(r"[0#?],+(\s|%|$)", section.strip()):
        return _plain(value)  # scientific, fractions, scaled by thousands: not worked out here
    whole, _, frac = section.partition(".")
    decimals = len(re.match(r"[0#?]*", frac).group()) if frac else 0
    return _formatted(value, decimals, commas="," in whole and "%" not in section, percent="%" in section)


def _round(value: float | int, decimals: int) -> Decimal:
    """Rounded like Excel (0.125 to 2 places is 0.13, not Python's 0.12)."""
    return Decimal(repr(value)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def _formatted(value: float | int, decimals: int, commas: bool, percent: bool) -> str:
    try:
        rounded = _round(value * 100 if percent else value, decimals)
    except ArithmeticError:  # too big to round (1E+300) or not a number: the plain value
        return _plain(value)
    return (f"{rounded:,f}" if commas else f"{rounded:f}") + ("%" if percent else "")


def _plain(value: float | int) -> str:
    """9876543210.0 -> 9876543210 (a phone typed as a number), 0.1 + 0.2 -> 0.3 (no float noise)."""
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(value, ".15g")
    return str(value)


def _duration(value: timedelta) -> str:
    """A duration format such as [h]:mm: 27:05, -0:01, 1:00:30 (seconds only when there are some)."""
    total = int(value.total_seconds())
    sign, total = ("-", -total) if total < 0 else ("", total)
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    return f"{sign}{h}:{m:02d}:{s:02d}" if s else f"{sign}{h}:{m:02d}"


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
    if isinstance(value, timedelta):
        return _duration(value)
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
            cut, cells = True, _trim(cells[:max_cols])
        out.append(cells)
    while out and not out[-1]:
        out.pop()
    return out, cut


def _xlsx_small_enough(data: bytes, max_mb: int) -> bool:
    """The parts openpyxl reads, unzipped, total at most max_mb (sizes from the zip's list, nothing opened)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return sum(p.file_size for p in z.infolist() if READ_PARTS.match(p.filename)) <= max_mb * 1024 * 1024


def _xlsx(data: bytes, max_rows: int, max_cols: int, max_sheets: int) -> list[dict]:
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)  # values, never formulas
    try:
        sheets = []
        for ws in wb.worksheets[:max_sheets]:
            # Whole rows: openpyxl builds every cell of a row anyway, and a cell far right must still say "cut".
            # A few extra rows are read, only to know the sheet goes on.
            raw = (
                [_cell(c.value, getattr(c, "number_format", "General")) for c in row]
                for row in ws.iter_rows(max_row=max_rows + 1 + LOOK_AHEAD)
            )
            rows, cut = _rows(raw, max_rows, max_cols)
            sheets.append({"name": ws.title, "rows": rows, "cut": cut})
        return sheets
    finally:
        wb.close()  # read_only keeps the file open until closed


def _longest_line(text: str) -> int:
    longest, start = 0, 0
    while True:
        end = text.find("\n", start)
        if end < 0:
            return max(longest, len(text) - start)
        longest, start = max(longest, end - start), end + 1


def _csv(data: bytes, max_rows: int, max_cols: int) -> list[dict]:
    try:
        text = data.decode("utf-8-sig")  # ₹ and Hindi; Excel's "CSV UTF-8" starts with a BOM
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")  # Excel's plain "CSV" on Windows
    if _longest_line(text) > MAX_LINE:
        raise AppError(422, "bad_file", "A line in this file is too long to show here. Download it to open it.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")  # some Excel setups use ";"
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    cells = ([c.strip()[:MAX_CELL] for c in row[: max_cols + 1]] for row in reader)  # cut before copying
    rows, cut = _rows(cells, max_rows, max_cols)
    return [{"name": "Sheet1", "rows": rows, "cut": cut}]


def read(name: str, data: Path | bytes) -> dict:
    """{"sheets": [{"name", "rows": [[text]], "cut"}]} for an .xlsx or .csv file. Blocking: run in a thread."""
    s = cfg().storage  # read once: every limit and message below uses the same values
    check(name, data.stat().st_size if isinstance(data, Path) else len(data))
    ext = _ext(name)
    if isinstance(data, Path):
        data = data.read_bytes()
    if not data or not file_check.is_valid(ext, data):
        raise AppError(422, "file_broken", "This file looks damaged, so it can't be shown. Download it to open it.")
    if ext == "xlsx" and not _xlsx_small_enough(data, s.preview_max_unzipped_mb):
        raise AppError(413, "too_big", "This file is too big to show here. Download it to open it.")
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
