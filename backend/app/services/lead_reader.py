"""Fill the "New internal lead" form from a file (Excel .xlsx or CSV).

Nothing is saved here: the file is read, its values are matched to the form's fields (the ones in
`InternalLeadIn`), and the person checks them and clicks Save as usual. Columns we have no field for come
back as `extra`: the person then chooses Add (kept as "Extra Info") or Reject (not saved) for each.

Two layouts are understood:
  - a table: the first row names the columns, each next row is one lead (the person picks the row);
  - a card: column A names the field, column B holds the value ("Phone | +91 98480 12345").

Safety: the file must pass `file_check` (real, whole, no zip bomb); only cell values are read, never formulas
(`data_only`); at most `max_rows` rows, MAX_COLS columns and MAX_CELL characters per cell are read.
"""

import csv
import io
import re
from datetime import date, datetime

from openpyxl import load_workbook

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.schemas.lead import InternalLeadIn
from app.services import file_check

# File size and row limits: config/leads.ini (file_max_mb, file_preview_rows, import_max_rows)
MAX_COLS = 50
MAX_CELL = 500  # characters kept from a cell we have no field for
CARD_ROWS = 50  # rows always read, so a "Field | Value" card is found and complete whatever max_rows is
MAX_SCAN = 20_000  # lines looked at, empty ones included (Excel can pad a sheet with thousands of empty rows)

# Our field (a field of InternalLeadIn) -> column names people actually use. Compared after _norm():
# lower case, punctuation turned into spaces ("Mobile No." -> "mobile no").
ALIASES = {
    "name": (
        "name",
        "contact",
        "contact name",
        "contact person",
        "person",
        "customer",
        "customer name",
        "buyer name",
        "full name",
        "client name",
    ),
    "company": (
        "company",
        "company name",
        "firm",
        "firm name",
        "organisation",
        "organization",
        "business",
        "business name",
        "brand",
    ),
    "email": ("email", "e mail", "email id", "email address", "mail", "mail id"),
    "phone": (
        "phone",
        "phone no",
        "phone number",
        "mobile",
        "mobile no",
        "mobile number",
        "contact no",
        "contact number",
        "whatsapp",
        "whatsapp no",
        "whatsapp number",
        "tel",
        "telephone",
        "cell",
    ),
    "country": ("country",),
    "buyer_type": ("buyer type", "type", "customer type", "business type", "buyer"),
    "category": ("category", "interested in", "product", "products", "product category"),
    "quantity": ("quantity", "qty", "volume", "order quantity", "moq"),
    "message": (
        "message",
        "requirement",
        "requirements",
        "what they need",
        "need",
        "needs",
        "notes",
        "note",
        "remarks",
        "remark",
        "comments",
        "comment",
        "details",
    ),
}
FIELD_OF = {alias: field for field, names in ALIASES.items() for alias in names}
# Same choices as the form's "Buyer type" list (internal-leads/page.tsx)
BUYER_TYPES = ("Distributor", "Retailer", "Importer", "Brand (private label)", "Other")
FIELDS = (
    "name",
    "company",
    "email",
    "phone",
    "country",
    "buyer_type",
    "category_slug",
    "quantity",
    "message",
)


def _max_len(field: str) -> int:
    """The form's own limit for a field, read from InternalLeadIn so both always agree."""
    for rule in InternalLeadIn.model_fields[field].metadata:
        if getattr(rule, "max_length", None):
            return rule.max_length
    return MAX_CELL


def _norm(header: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", header.lower()).split())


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


def _table(filename: str, data: bytes, max_rows: int) -> tuple[list[list[str]], bool]:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext == "xls":
        raise AppError(
            422, "file_type", "Old Excel files (.xls) can't be read. In Excel, use Save As > .xlsx."
        )
    if ext not in ("xlsx", "csv"):
        raise AppError(422, "file_type", "Please choose an Excel (.xlsx) or CSV file.")
    max_mb = cfg().leads.file_max_mb  # read once: the check and the message use the same value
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
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")  # some Excel setups use ";"
        except csv.Error:
            dialect = csv.excel
        try:
            reader = csv.reader(io.StringIO(text), dialect)
            return _filled(([c.strip() for c in row[:MAX_COLS]] for row in reader), max_rows)
        except csv.Error as e:
            raise AppError(422, "bad_file", "Could not read this CSV file.") from e


def _category(text: str, categories: dict[str, str]) -> str:
    return categories.get(text.lower(), "") or categories.get(_norm(text), "")


def _buyer_type(text: str) -> str:
    t = text.lower()
    return next((b for b in BUYER_TYPES if b.lower() == t or b.lower().startswith(t[:5]) and len(t) >= 5), "")


def _lead(pairs: list[tuple[str, str]], categories: dict[str, str]) -> dict:
    """[(column name, value), ...] -> {"fields": the form's fields ("" = not in the file), "extra": the rest}."""
    fields = dict.fromkeys(FIELDS, "")
    extra: dict[str, str] = {}
    for header, value in pairs:
        if not value:
            continue
        field = FIELD_OF.get(_norm(header))
        if field == "category" and (slug := _category(value, categories)):
            fields["category_slug"] = fields["category_slug"] or slug
        elif field == "buyer_type" and (kind := _buyer_type(value)):
            fields["buyer_type"] = fields["buyer_type"] or kind
        elif field and field not in ("category", "buyer_type") and not fields[field]:
            one_line = field != "message"
            fields[field] = (" ".join(value.split()) if one_line else value)[: _max_len(field)]
        else:  # no field for it, a value we couldn't match (an unknown category) or a second phone column
            extra[header[:100] or "(no name)"] = value[:MAX_CELL]
    return {"fields": fields, "extra": extra}


def max_bytes() -> int:
    """Biggest file read (config/leads.ini file_max_mb)."""
    return cfg().leads.file_max_mb * 1024 * 1024


def read(filename: str, data: bytes, categories: dict[str, str], max_rows: int | None = None) -> dict:
    """The file's leads, ready for the form. `categories`: name or slug (lower case) -> slug.
    `max_rows`: rows returned at most (leads.ini file_preview_rows to pick one, import_max_rows for a
    bulk import)."""
    if max_rows is None:
        max_rows = cfg().leads.file_preview_rows
    table, unsure = _table(filename, data, max(max_rows, CARD_ROWS))
    if not table:
        raise AppError(422, "empty", "This file has no data.")
    # Columns really used (Excel pads every row with empty cells up to MAX_COLS)
    width = max(max(i for i, c in enumerate(r) if c) + 1 for r in table)
    known_across = sum(_norm(h) in FIELD_OF for h in table[0])
    known_down = sum(bool(r) and _norm(r[0]) in FIELD_OF for r in table)
    if width <= 3 and known_down >= 2 and known_down > known_across:  # a card: "Field | Value" per row
        leads = [_lead([(r[0], " ".join(c for c in r[1:] if c)) for r in table], categories)]
        more = False
    else:  # a table: headers on top, one lead per row
        headers = table[0]
        body = table[1:]
        if not body:
            raise AppError(422, "empty", "This file has column names but no rows under them.")
        more = (
            len(body) > max_rows or unsure
        )  # unsure: too many empty lines to look past, so never promise "all"
        leads = [_lead(list(zip(headers, r)), categories) for r in body[:max_rows]]
    return {"leads": leads, "more_rows": more}
