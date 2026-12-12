"""Admin console routes. Every number here comes from the database (backlog D6: no fake stats)."""

from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config.ini import cfg, effective_with_sources, reload_now
from app.core.database import get_db
from app.core.deps import current_user, require_permission
from app.core.modules import area, visible
from app.core.permissions import PERMISSIONS, effective_permissions
from app.models.audit import AuditLog
from app.models.catalog import Category, Product
from app.models.user import User
from app.schemas.auth import (
    ApproveIn,
    JobTitleIn,
    PermissionsIn,
    RejectIn,
    UserCreateIn,
    UserOut,
    UserPatchIn,
)
from app.schemas.catalog import AdminCategoryOut, CategoryPatchIn, ProductIn, ProductOut, ProductPatchIn
from app.schemas.lead import LeadOut
from app.services import (
    analytics_service,
    attendance_service,
    audit_service,
    auth_service,
    calendar_service,
    catalog_service,
    file_service,
    job_title_service,
    lead_service,
    protected_service,
    role_service,
)

router = APIRouter()


@router.get("/stats")
async def stats(
    user: User = Depends(require_permission("staff.approve")), db: AsyncSession = Depends(get_db)
):
    users = dict((await db.execute(select(User.status, func.count()).group_by(User.status))).all())
    shop = visible(user, "website_admin")  # null = that area is hidden (config/modules.ini)
    # Company-wide lead numbers only for people who may see every lead; null = the tiles are hidden
    see_leads = "leads.view_all" in effective_permissions(user)
    leads = await lead_service.counts(db) if see_leads else {}
    this_week, last_week = await lead_service.weekly_counts(db) if see_leads else (None, None)
    return {
        "leads_total": sum(leads.values()) if see_leads else None,
        # The same enquiries as people (same phone or email = one person, as the Leads page groups them):
        # "14 enquiries from 5 people", so the two pages' numbers explain each other
        "leads_people": await lead_service.people_count(db) if see_leads else None,
        "leads_overdue": await lead_service.overdue_count(db) if see_leads else None,  # Needs you
        "leads_new": leads.get("new", 0) if see_leads else None,
        "leads_this_week": this_week,
        "leads_last_week": last_week,
        "staff_pending": users.get("pending", 0),
        "staff_active": users.get("active", 0),
        "products": await db.scalar(select(func.count()).select_from(Product).where(Product.is_active))
        if shop
        else None,
        "categories": await db.scalar(select(func.count()).select_from(Category).where(Category.is_active))
        if shop
        else None,
    }


@router.get("/permissions")
async def permissions(user: User = Depends(require_permission("staff.approve"))):
    # can_give: may this person tick or untick it for someone (protected ones: plan F). The list itself stays hidden.
    return [
        {"key": k, "label": v, "can_give": role_service.can_give_key(user, k)} for k, v in PERMISSIONS.items()
    ]


class ProtectedIn(BaseModel):
    protected: bool


@router.get("/protected-permissions")
async def protected_list(
    _: User = Depends(require_permission("roles.manage")), db: AsyncSession = Depends(get_db)
):
    """Plan F: the protected list (the super admin only)."""
    await protected_service.load(db)
    return protected_service.listing()


@router.put("/protected-permissions/{key}")
async def protected_set(
    data: ProtectedIn,
    key: str = Path(pattern=r"^[a-z_.]{1,60}$"),
    user: User = Depends(require_permission("roles.manage")),
    db: AsyncSession = Depends(get_db),
):
    return await protected_service.set_key(db, user, key, data.protected)


@router.get("/users", response_model=list[UserOut])
async def users(
    status: str | None = None,
    _: User = Depends(require_permission("staff.approve")),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.list_users(db, status)


@router.post("/users/{user_id}/approve", response_model=UserOut)
async def approve_user(
    user_id: int,
    data: ApproveIn,
    admin: User = Depends(require_permission("staff.approve")),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.approve(db, admin, user_id, data.permissions)


@router.post("/users", status_code=201)
async def create_user(
    data: UserCreateIn,
    admin: User = Depends(require_permission("staff.approve")),
    db: AsyncSession = Depends(get_db),
):
    """User Creation Form. The one-time password is shown to the admin once, never stored readable."""
    user, temp_password = await auth_service.create_user(db, admin, data)
    return {"user": UserOut.model_validate(user).model_dump(), "temp_password": temp_password}


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: int,
    data: UserPatchIn,
    admin: User = Depends(require_permission("staff.approve")),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.update_user(db, admin, user_id, data.model_dump(exclude_unset=True))


class StatusIn(BaseModel):
    status: Literal["active", "disabled"]


@router.post("/users/{user_id}/status", response_model=UserOut)
async def set_user_status(
    user_id: int,
    data: StatusIn,
    admin: User = Depends(require_permission("staff.approve")),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.set_status(db, admin, user_id, data.status)


@router.post("/users/{user_id}/reject", response_model=UserOut)
async def reject_user(
    user_id: int,
    data: RejectIn,
    approver: User = Depends(require_permission("staff.approve")),
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.reject(db, approver, user_id, data.reason)


@router.put("/users/{user_id}/permissions", response_model=UserOut)
async def set_user_permissions(
    user_id: int,
    data: PermissionsIn,
    admin: User = Depends(require_permission("staff.approve")),  # and admin only (auth_service)
    db: AsyncSession = Depends(get_db),
):
    return await auth_service.set_permissions(db, admin, user_id, data.permissions)


@router.get("/job-titles")
async def job_titles(
    _: User = Depends(require_permission("staff.approve")), db: AsyncSession = Depends(get_db)
):
    return await job_title_service.list_titles(db)


@router.post("/job-titles", status_code=201)
async def add_job_title(
    data: JobTitleIn,
    admin: User = Depends(require_permission("staff.approve")),
    db: AsyncSession = Depends(get_db),
):
    """Admin only (job_title_service). An existing title (any case) comes back as it is spelled."""
    return {"name": await job_title_service.add(db, admin, data.name)}


@router.post("/products", response_model=ProductOut, status_code=201, dependencies=area("website_admin"))
async def create_product(
    data: ProductIn,
    user: User = Depends(require_permission("catalog.edit")),
    db: AsyncSession = Depends(get_db),
):
    return await catalog_service.create_product(db, user, data)


@router.get("/categories", response_model=list[AdminCategoryOut], dependencies=area("website_admin"))
async def all_categories(
    _: User = Depends(require_permission("catalog.edit")), db: AsyncSession = Depends(get_db)
):
    return await catalog_service.admin_categories(db)


@router.patch(
    "/categories/{category_id}", response_model=AdminCategoryOut, dependencies=area("website_admin")
)
async def switch_category(
    category_id: int,
    data: CategoryPatchIn,
    user: User = Depends(require_permission("catalog.edit")),
    db: AsyncSession = Depends(get_db),
):
    """Show or hide a category on the website (with its subcategories and products)."""
    return await catalog_service.set_category_active(db, user, category_id, data.is_active)


@router.get("/products", response_model=list[ProductOut], dependencies=area("website_admin"))
async def all_products(
    _: User = Depends(require_permission("catalog.edit")), db: AsyncSession = Depends(get_db)
):
    return await catalog_service.list_products(db, include_hidden=True)


@router.patch("/products/{product_id}", response_model=ProductOut, dependencies=area("website_admin"))
async def update_product(
    product_id: int,
    data: ProductPatchIn,
    user: User = Depends(require_permission("catalog.edit")),
    db: AsyncSession = Depends(get_db),
):
    # Only the fields sent are changed (the rest stay as they are)
    return await catalog_service.update_product(db, user, product_id, data.model_dump(exclude_unset=True))


@router.get("/leads", response_model=list[LeadOut])
async def all_leads(
    status: str | None = None,
    owner: int | None = None,
    sla: str | None = None,
    source: str | None = Query(None, max_length=30),  # e.g. "koko", "internal"
    offset: int = Query(0, ge=0),  # next page: offset = leads already shown (page size: config/leads.ini)
    user: User = Depends(require_permission("leads.view_all")),
    db: AsyncSession = Depends(get_db),
):
    return await lead_service.list_for(
        db,
        user,
        status,
        owner,
        sla,
        all_leads=True,
        limit=cfg().leads.admin_page_size,
        offset=offset,
        source=source,
    )


class AssignIn(BaseModel):
    user_id: int


@router.post("/leads/{lead_id}/assign", status_code=204)
async def assign_lead(
    lead_id: int,
    data: AssignIn,
    user: User = Depends(require_permission("leads.view_all")),
    db: AsyncSession = Depends(get_db),
):
    await lead_service.assign(db, user, lead_id, data.user_id)


@router.get("/sla")
async def sla_settings(_: User = Depends(require_permission("leads.view_all"))):
    """Current SLA targets (edit config/sla.ini; applies within seconds)."""
    return cfg().sla.model_dump() | {"work_hours": f"{cfg().app.shift_start}-{cfg().app.shift_end}"}


@router.get("/approvals")
async def approvals(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    """One inbox: each section only if you may approve it (null = not yours). `approved` and `rejected`
    are the decided sign-ups (newest decision first), with the name of who decided."""
    perms = effective_permissions(user)
    staff = "staff.approve" in perms
    signups = await auth_service.list_users(db, "pending") if staff else None
    return {
        "signups": [UserOut.model_validate(u).model_dump() for u in signups] if signups is not None else None,
        "approved": await auth_service.decided(db, "approved") if staff else None,
        "rejected": await auth_service.decided(db, "rejected") if staff else None,
        "regularizations": await attendance_service.list_regularizations(db, status="pending")
        if "attendance.manage" in perms and visible(user, "attendance")
        else None,
        "file_deletes": await file_service.delete_requests(db, user) if "files.approve" in perms else None,
        # config/app.ini require_verified_email = false: a sign-up's email is NOT proven to be theirs
        "email_checks_off": (not cfg().app.require_verified_email) if staff else None,
    }


@router.get("/analytics", dependencies=area("analytics"))
async def analytics(
    user: User = Depends(require_permission("staff.approve")), db: AsyncSession = Depends(get_db)
):
    out = await analytics_service.summary(db)
    # Sections of hidden areas are null (config/modules.ini)
    if not visible(user, "attendance"):
        out["attendance"] = None
    if not visible(user, "order_boards"):
        out["boards"] = None
    return out


@router.get("/alerts", dependencies=area("alerts"))
async def alerts(
    user: User = Depends(require_permission("staff.approve")), db: AsyncSession = Depends(get_db)
):
    c = cfg()
    return {
        "rules": {
            "board_thresholds": c.alerts.thresholds,
            "channels": c.alerts.channels,
            "sla": c.sla.model_dump(),
        },
        "log": [
            a
            for a in await analytics_service.alert_log(db)
            if a["kind"] != "board.alert" or visible(user, "order_boards")
        ],
    }


@router.get("/config")
async def config_view(_: User = Depends(require_permission("staff.approve"))):
    """Effective tunable settings and their source. Secrets are never listed (they are in .env only)."""
    return effective_with_sources()


@router.post("/config/reload")
async def config_reload(
    user: User = Depends(require_permission("staff.approve")), db: AsyncSession = Depends(get_db)
):
    reload_now()
    audit_service.record(db, actor=user, action="config.reloaded", entity_type="config")
    await db.commit()
    return effective_with_sources()


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor_label: str
    action: str
    entity_type: str
    entity_id: str | None
    after: dict | None

    model_config = {"from_attributes": True}


@router.get("/audit", response_model=list[AuditOut], dependencies=area("audit"))
async def audit(
    limit: int = Query(100, ge=1, le=500),
    _: User = Depends(require_permission("audit.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = await db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 500)))
    return list(rows.all())


class HolidayIn(BaseModel):
    day: date
    name: str = Field(min_length=2, max_length=100)  # "a" is not a holiday name (TC-SET-08)

    @field_validator("name", mode="before")
    @classmethod
    def trimmed(cls, v):
        return v.strip() if isinstance(v, str) else v


class HolidayOut(BaseModel):  # not HolidayIn: an old 1-letter holiday must still be listed
    day: date
    name: str
    id: int

    model_config = {"from_attributes": True}


# Holidays: no module switch. Lead SLA deadlines skip them, so they stay editable when attendance is off.
@router.get("/holidays", response_model=list[HolidayOut])
async def holidays(
    year: int, _: User = Depends(require_permission("calendar.edit")), db: AsyncSession = Depends(get_db)
):
    return await calendar_service.list_holidays(db, year)


@router.post("/holidays", response_model=HolidayOut, status_code=201)
async def add_holiday(
    data: HolidayIn,
    user: User = Depends(require_permission("calendar.edit")),
    db: AsyncSession = Depends(get_db),
):
    return await calendar_service.add_holiday(db, user, data.day, data.name)


@router.delete("/holidays/{holiday_id}", status_code=204)
async def remove_holiday(
    holiday_id: int,
    user: User = Depends(require_permission("calendar.edit")),
    db: AsyncSession = Depends(get_db),
):
    await calendar_service.remove_holiday(db, user, holiday_id)
