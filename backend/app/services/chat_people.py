"""KJS Chat: a person's profile, for the side panel that opens when you click someone in a chat.

Any logged-in staff member may see any active colleague's work details here (chat is for everyone; decided by
Kunal, 14 Dec 2026, including phone and email). Exactly these fields, nothing more: no birthday, role,
permissions or attendance (today's attendance stays in the Employees window, which needs people.view).
A disabled, waiting or unknown account = 404, the same answer for all three.
The photo: the newest picture in the person's profile files (auth/profile.py photo_id, as UserCard picks it).
Every staff member may already open profile photos (auth/profile.py), so the panel shows it with /files/{id}/view.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.user import User
from app.services.auth.profile import photo_id
from app.services.people_service import department


async def profile(db: AsyncSession, user_id: int) -> dict:
    u = await db.get(User, user_id)
    if u is None or u.status != "active":
        raise AppError(404, "not_found", "This person was not found.")
    boss = await db.get(User, u.reporting_to) if u.reporting_to else None
    return {
        "id": u.id,
        "name": u.name,
        "job_title": u.job_title or "",
        # The department as the list spells it; a branch not on the list is shown as typed
        "department": department(u.branch) or " ".join((u.branch or "").split()),
        "manager": {"id": boss.id, "name": boss.name} if boss and boss.status == "active" else None,
        "email": u.email,
        "phone": u.phone or "",
        "employee_code": u.employee_code or "",
        "photo_file_id": await photo_id(db, u.id),
    }
