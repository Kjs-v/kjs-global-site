"""The leads page (plan E): one list of enquiries and imported records, give many at once, Excel.

Open with `leads.assign` (protected); the Excel also needs `leads.download` (protected; no PIN yet: later).
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.user import User
from app.services import audit_service, leads_hub_service
from app.services.leads_hub import download, page

router = APIRouter()


async def _reader(user: User = Depends(current_user)) -> User:
    """Who may read the list: anyone who works leads (leads.view), sees them all (leads.view_all) or gives them out
    (leads.assign, protected: it may be given to someone without leads.view). What each sees: the service."""
    perms = effective_permissions(user)
    if not perms & {"leads.view", "leads.assign", "leads.view_all"}:
        raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": "leads.view"})
    return user


def _filters(
    kind: str | None = Query(None, max_length=10),
    state: str | None = Query(None, max_length=20),
    result: str | None = Query(None, max_length=40),  # "" = no result yet
    category: str | None = Query(None, max_length=80),
    country: str | None = Query(None, max_length=80),
    person: int | None = Query(None, ge=1, le=2**31 - 1),
    q: str | None = Query(None, max_length=100),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    order: str = Query("new", pattern="^(new|old)$"),
    source: str | None = Query(None, max_length=10),  # website | koko | internal (no imported records then)
) -> dict:
    return {
        "source": source,
        "kind": kind,
        "state": state,
        "result": result,
        "category": category,
        "country": country,
        "person": person,
        "q": q,
        "date_from": date_from,
        "date_to": date_to,
        "order": order,
    }


@router.get("")
async def listing(
    f: dict = Depends(_filters),
    offset: int = Query(0, ge=0),
    user: User = Depends(_reader),  # staff see their own + unassigned buyers only
    db: AsyncSession = Depends(get_db),
):
    return await page.listing(db, user, f, offset)


@router.get("/countries")
async def countries(user: User = Depends(_reader), db: AsyncSession = Depends(get_db)):
    return await page.countries(db, user)


@router.get("/people")
async def people(_: User = Depends(require_permission("leads.assign")), db: AsyncSession = Depends(get_db)):
    return await page.people(db)


class Share(BaseModel):
    user_id: int = Field(ge=1, le=2**31 - 1)
    count: int | None = Field(default=None, ge=0, le=100000)  # None for everyone = split evenly


class AssignIn(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=2000)  # "lead:12", "record:7", in the order to give them
    people: list[Share] = Field(min_length=1, max_length=50)


@router.post("/assign")
async def assign(
    data: AssignIn,
    user: User = Depends(require_permission("leads.assign")),
    db: AsyncSession = Depends(get_db),
):
    return await leads_hub_service.assign(db, user, data.keys, [p.model_dump() for p in data.people])


@router.get("/export")
async def export(
    f: dict = Depends(_filters),
    user: User = Depends(require_permission("leads.assign")),
    db: AsyncSession = Depends(get_db),
):
    """Excel of every row matching the filters. Customer contacts leave the portal: leads.download too."""
    if "leads.download" not in effective_permissions(user):
        raise AppError(403, "forbidden", "You don't have permission to do this.", {"needs": "leads.download"})
    data = await download.excel(db, user, f)
    audit_service.record(
        db,
        actor=user,
        action="leads.downloaded",
        entity_type="lead",
        after={k: (str(v) if isinstance(v, date) else v) for k, v in f.items() if v not in (None, "")},
    )
    await db.commit()
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="KJS_leads.xlsx"', "Cache-Control": "no-store"},
    )
