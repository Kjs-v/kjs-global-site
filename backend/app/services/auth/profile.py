"""The person's own profile, and who may change a profile photo."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.permissions import effective_permissions
from app.models.user import User
from app.services import audit_service, file_service, role_service


# Profile photos are files owned by the user ("user", "<id>"). Every staff member may see them (they show
# next to names); only the person or someone who manages staff may upload one. The account must exist, and
# an admin's photo is only an admin's to change (same rule as "only an admin makes someone an admin").
async def _photo_access(db: AsyncSession, user: User, owner_id: str, action: str) -> bool:
    if action == "read":
        return True
    if owner_id == str(user.id):
        return True
    if "staff.approve" not in effective_permissions(user) or not owner_id.isdigit():
        return False
    owner = await db.get(User, int(owner_id))
    if owner is None:
        return False
    try:  # the same rule as every other change to a person: only people below you (roles rule 2)
        role_service.check_can_change(user, owner)
    except AppError:
        return False
    return True


# Pictures only (TC-PROF-06): a GIF, PDF or video is refused, not saved as a broken "photo"
file_service.register_owner(
    "user", _photo_access, types={"jpg", "jpeg", "png", "webp"}, shrink=True
)  # small, no GPS (R43)


# ---------- Profile ----------
async def profile_out(db: AsyncSession, u: User) -> dict:
    boss = await db.get(User, u.reporting_to) if u.reporting_to else None
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "phone": u.phone or "",
        "role": u.role,
        "categories": u.categories or [],
        "notify_email": u.notify_email,
        "notify_whatsapp": u.notify_whatsapp,
        "theme": u.theme,
        # Set by the admin; shown read-only on the profile
        "employee_code": u.employee_code,
        "branch": u.branch,
        "job_title": u.job_title,
        "reporting_to_name": boss.name if boss else "",
    }


async def update_profile(db: AsyncSession, user: User, changes: dict) -> dict:
    before = {k: getattr(user, k) for k in changes}
    for k, v in changes.items():
        setattr(user, k, v.strip() if isinstance(v, str) else v)
    audit_service.record(
        db,
        actor=user,
        action="user.profile",
        entity_type="user",
        entity_id=user.id,
        before=before,
        after=changes,
    )
    await db.commit()
    return await profile_out(db, user)
