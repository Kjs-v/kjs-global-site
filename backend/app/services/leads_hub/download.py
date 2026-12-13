"""The Excel download of the rows matching the filters."""

import asyncio
import io

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import (
    func,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import tz
from app.core.config.ini import cfg
from app.core.errors import AppError
from app.models.user import User
from app.services.leads_hub.filters import _check, _union

# ---------- Excel ----------
HEADS = [
    "Kind",
    "Name",
    "Company",
    "Email",
    "Phone",
    "Country",
    "Category",
    "Status",
    "Result",
    "Person",
    "Created",
]


async def excel(db: AsyncSession, user: User, f: dict) -> bytes:
    _check(f)
    u = _union(user, f)
    if u is None:
        return await asyncio.to_thread(_book, [])
    n = await db.scalar(select(func.count()).select_from(u))
    most = cfg().leads.download_max_rows
    if n > most:
        raise AppError(
            422, "too_many", f"{n} rows match: narrow the filters to {most} or fewer.", {"max": most}
        )
    rows = (
        (
            await db.execute(
                select(u, User.name.label("person"))
                .outerjoin(User, User.id == u.c.person_id)
                .order_by(u.c.created_at.desc())
            )
        )
        .mappings()
        .all()
    )
    out = [
        [
            "Enquiry" if r["kind"] == "lead" else "Imported record",
            r["name"],
            r["company"],
            r["email"],
            r["phone"],
            r["country"],
            r["category"],
            (r["status"] or "").replace("_", " "),
            r["result"],
            r["person"] or "",
            r["created_at"].astimezone(tz()).strftime("%Y-%m-%d %H:%M"),
        ]
        for r in rows
    ]
    return await asyncio.to_thread(_book, out)  # openpyxl is slow and blocking: never on the event loop


def _text(ws, v):
    """Plain text as is; text Excel would read as a formula ("=", "+", "-", "@" first) in a cell marked text."""
    v = ILLEGAL_CHARACTERS_RE.sub("", str(v or ""))
    if v[:1] not in ("=", "+", "-", "@"):
        return v
    c = WriteOnlyCell(ws, value=v)
    c.data_type = "s"  # text only, never a formula
    return c


def _book(rows: list[list]) -> bytes:
    """Streamed (write-only): each row is written once, never read back, so 20 000 rows take seconds and little
    memory (a normal sheet re-scans every cell per row)."""
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Leads")
    for i, h in enumerate(HEADS, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, len(h) + 4)
    ws.freeze_panes = "A2"
    font = Font(bold=True, color="FFFFFF")
    fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    heads = []
    for h in HEADS:
        c = WriteOnlyCell(ws, value=h)
        c.font, c.fill = font, fill
        heads.append(c)
    ws.append(heads)
    for row in rows:
        ws.append([_text(ws, v) for v in row])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
