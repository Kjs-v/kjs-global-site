"""Excel download of imported buyer records (plan C step 2), with the Auto-assign page's filters.

Not on a route yet: the download comes with the leads page (plan E), behind leads.download AND the Mailing PIN.
Every cell is written as text (never a formula: a company called "=HYPERLINK(...)" stays words). At most
assign.ini export_max_rows rows; past that the download is refused, never cut quietly.
"""

import asyncio
import io
from datetime import date, timedelta

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg
from app.core.errors import AppError
from app.core.outcomes import OUTCOMES
from app.models.batch import Batch, BuyerRecord, RecordList
from app.models.user import User
from app.services.attendance_service import to_utc, tz

HEADS = [
    "Company",
    "Contact",
    "Email",
    "Phone",
    "Country",
    "Website",
    "Category",
    "Status",
    "Result",
    "Note",
    "Call back on",
    "Person",
    "Finished at",
    "File",
    "Lead #",
]
STATUSES = ("new", "assigned", "done", "skipped", "call_back")


def _where(
    result: str | None,
    status: str | None,
    category: str | None,
    user_id: int | None,
    list_id: int | None,
    done_from: date | None,
    done_to: date | None,
) -> list:
    out = []
    if result is not None:
        out.append(BuyerRecord.result == result)  # "" = no result yet
    if status:
        out.append(BuyerRecord.status == status)
    if category:
        out.append(BuyerRecord.category == category)
    if user_id:
        out.append(Batch.user_id == user_id)
    if list_id:
        out.append(BuyerRecord.list_id == list_id)
    if done_from:
        out.append(BuyerRecord.done_at >= to_utc(done_from, "00:00"))
    if done_to:
        out.append(BuyerRecord.done_at < to_utc(done_to + timedelta(days=1), "00:00"))
    return out


async def excel(db: AsyncSession, **filters) -> bytes:
    if filters.get("status") and filters["status"] not in STATUSES:
        raise AppError(422, "bad_status", "Pick a status from the list.")
    labels = {o["key"]: o["label"] for o in OUTCOMES}
    if filters.get("result") and filters["result"] not in labels:
        raise AppError(422, "bad_result", "Pick a result from the list.")
    where = _where(**filters)
    base = select(BuyerRecord).outerjoin(Batch, Batch.id == BuyerRecord.batch_id).where(*where)
    most = cfg().assign.export_max_rows
    n = await db.scalar(select(func.count()).select_from(base.subquery()))
    if n > most:
        raise AppError(
            422, "too_many", f"{n} records match: narrow the filters to {most} or fewer.", {"max": most}
        )
    rows = (
        await db.execute(
            select(BuyerRecord, User.name, RecordList.name)
            .outerjoin(Batch, Batch.id == BuyerRecord.batch_id)
            .outerjoin(User, User.id == Batch.user_id)
            .outerjoin(RecordList, RecordList.id == BuyerRecord.list_id)
            .where(*where)
            .order_by(BuyerRecord.id)
        )
    ).all()
    out = [
        [
            r.company,
            r.contact_name,
            r.email,
            r.phone,
            r.country,
            r.website,
            r.category,
            r.status.replace("_", " "),
            labels.get(r.result, r.result),
            r.outcome,
            r.call_back_on.isoformat() if r.call_back_on else "",
            person or "",
            r.done_at.astimezone(tz()).strftime("%Y-%m-%d %H:%M") if r.done_at else "",
            file or "",
            str(r.lead_id or ""),
        ]
        for r, person, file in rows
    ]
    return await asyncio.to_thread(_book, out)  # openpyxl is slow and blocking: never on the event loop


def _clean(v) -> str:
    """Text Excel can hold: control characters (a vertical tab pasted in a name) would fail the whole file."""
    return ILLEGAL_CHARACTERS_RE.sub("", v or "")


def _text(ws, v: str):
    """Plain text as is; text Excel would read as a formula ("=", "+", "-", "@" first) in a cell marked text."""
    if v[:1] not in ("=", "+", "-", "@"):
        return v
    c = WriteOnlyCell(ws, value=v)
    c.data_type = "s"  # text only, never a formula
    return c


def _book(rows: list[list[str]]) -> bytes:
    """Streamed (write-only): each row is written once and never read back, so 20 000 rows take seconds and
    little memory (a normal sheet re-scans every cell per row). Every cell is text, never a formula."""
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Records")
    for i, h in enumerate(HEADS, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, len(h) + 4)
    ws.freeze_panes = "A2"
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    heads = []
    for h in HEADS:
        c = WriteOnlyCell(ws, value=h)
        c.font, c.fill = head_font, head_fill
        heads.append(c)
    ws.append(heads)
    for row in rows:
        ws.append([_text(ws, _clean(v)) for v in row])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
