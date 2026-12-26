"""Read an uploaded Excel (.xlsx) or CSV file into rows of text. Shared by the lead form (lead_reader.py) and the
holiday upload (holiday_import.py).

Safety: the file must pass `file_check` (real, whole, no zip bomb); only cell values are read, never formulas.
"""

import csv
import io
from datetime import date, datetime

from openpyxl import load_workbook

from app.core.errors import AppError
from app.services import file_check

MAX_COLS = 50
DELIMITERS = ",;\t"  # between the cells of a CSV; some Excel setups use ";"
MAX_SCAN = 20_000  # lines looked at, empty ones included (Excel can pad a sheet with thousands of empty rows)


def _text(value) -> str:
    """A cell as text. Excel keeps a phone typed as a number as 9876543210.0: shown without the ".0"."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()[:10]
    return str(value).strip()


def _filled(rows, max_rows: int) -> tuple[list[list[str]], bool]:
    """The non-empty rows: the header + up to max_rows + 1 (one extra, so the caller can tell there are more).
    Empty rows are skipped while reading, so blank lines never push real rows past the limit.
    Second value True = we stopped at MAX_SCAN lines and may not have seen every row."""
    out: list[list[str]] = []
    for n, row in enumerate(rows):
        if n >= MAX_SCAN:
            return out, True
        if any(row):  # Excel files often carry empty formatted rows
            out.append(row)
            if len(out) > max_rows + 1:
                break
    return out, False


def _delimiter(text: str) -> str:
    """The one found on the most of the first lines; a draw = the first of DELIMITERS (the comma)."""
    lines = text[:4096].splitlines()
    return max(DELIMITERS, key=lambda d: sum(d in line for line in lines))


def read_table(filename: str, data: bytes, max_rows: int, max_mb: int) -> tuple[list[list[str]], bool]:
    """The filled rows of the first sheet as text, and True when not every row may have been seen (see _filled)."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext == "xls":
        raise AppError(
            422, "file_type", "Old Excel files (.xls) can't be read. In Excel, use Save As > .xlsx."
        )
    if ext not in ("xlsx", "csv"):
        raise AppError(422, "file_type", "Please choose an Excel (.xlsx) or CSV file.")
    if len(data) > max_mb * 1024 * 1024:
        raise AppError(413, "too_big", f"Max {max_mb} MB for a file to read.")
    if not data or not file_check.is_valid(ext, data):
        raise AppError(422, "file_broken", f"This file looks damaged, or isn't really a .{ext} file.")
    if ext == "xlsx":
        try:
            ws = load_workbook(
                io.BytesIO(data), read_only=True, data_only=True
            ).active  # values, never formulas
            return _filled(
                ([_text(c) for c in row] for row in ws.iter_rows(max_col=MAX_COLS, values_only=True)),
                max_rows,
            )
        except Exception as e:  # noqa: BLE001 - openpyxl raises many kinds of error for a bad file
            raise AppError(422, "bad_file", "Could not read this Excel file.") from e
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")  # Excel's "CSV" on Windows
        try:
            how = {"dialect": csv.Sniffer().sniff(text[:4096], delimiters=DELIMITERS)}
        except csv.Error:  # a short file, or a title line above the column names
            how = {"delimiter": _delimiter(text)}
        try:
            reader = csv.reader(io.StringIO(text), **how)
            return _filled(([c.strip() for c in row[:MAX_COLS]] for row in reader), max_rows)
        except csv.Error as e:
            raise AppError(422, "bad_file", "Could not read this CSV file.") from e
