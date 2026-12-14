"""KJS Chat PR 4: a colleague's profile for the side panel (GET /chat/people/{id}).
Any logged-in staff member sees exactly the agreed work details (phone and email included, decided 14 Dec 2026)
and nothing else; a disabled, waiting or unknown account is 404; the photo is the newest profile picture."""

from datetime import date

from sqlalchemy import update

from app.core.database import AsyncSessionLocal
from app.models.user import User
from tests.conftest import HDR, login, make_user, real_png
from tests.helpers.chat import C, _team

FIELDS = {
    "id",
    "name",
    "job_title",
    "department",
    "manager",
    "email",
    "phone",
    "employee_code",
    "photo_file_id",
}


async def _set(user_id: int, **values) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(**values))
        await db.commit()


async def test_needs_login(client):
    ids = await _team("asha")
    assert (await client.get(f"{C}/people/{ids['asha']}")).status_code == 401


async def test_shows_exactly_the_work_details(client):
    ids = await _team("asha", "ravi", "boss")
    await _set(
        ids["ravi"],
        job_title="Sales executive",
        branch="  sales ",
        phone="+91 98765 43210",
        employee_code="KJS-1013",
        reporting_to=ids["boss"],
        date_of_birth=date(1999, 5, 4),  # never sent
    )
    await login(client, "asha@kjsindia.com")  # an ordinary colleague, no special permission
    r = await client.get(f"{C}/people/{ids['ravi']}")
    assert r.status_code == 200, r.text
    p = r.json()
    assert set(p) == FIELDS  # nothing else: no birthday, role, permissions or attendance
    assert p["name"] == "ravi" and p["email"] == "ravi@kjsindia.com" and p["phone"] == "+91 98765 43210"
    assert p["job_title"] == "Sales executive" and p["employee_code"] == "KJS-1013"
    assert p["department"] in ("Sales", "sales")  # the list's spelling when Sales is on it, else as typed
    assert p["manager"] == {"id": ids["boss"], "name": "boss"} and p["photo_file_id"] is None


async def test_empty_details_and_a_disabled_manager(client):
    ids = await _team("asha", "ravi", "boss")
    await _set(ids["ravi"], reporting_to=ids["boss"])
    await _set(ids["boss"], status="disabled")
    await login(client, "asha@kjsindia.com")
    p = (await client.get(f"{C}/people/{ids['ravi']}")).json()
    assert p["manager"] is None and p["phone"] == "" and p["job_title"] == "" and p["department"] == ""


async def test_disabled_waiting_and_unknown_people_are_404(client):
    ids = await _team("asha", "gone")
    waiting = await make_user("new@kjsindia.com", status="pending")
    await _set(ids["gone"], status="disabled")
    await login(client, "asha@kjsindia.com")
    for uid in (ids["gone"], waiting.id, 999999):
        r = await client.get(f"{C}/people/{uid}")
        assert r.status_code == 404 and r.json()["code"] == "not_found", uid


async def test_the_photo_is_the_newest_profile_picture_and_colleagues_can_open_it(client):
    ids = await _team("asha", "ravi")
    await login(client, "ravi@kjsindia.com")
    ids_up = []
    for _ in range(2):
        r = await client.post(
            "/api/v1/files",
            data={"owner_type": "user", "owner_id": str(ids["ravi"])},
            files={"file": ("me.png", real_png(), "image/png")},
            headers=HDR,
        )
        assert r.status_code == 201, r.text
        ids_up.append(r.json()["id"])
    await login(client, "asha@kjsindia.com")
    p = (await client.get(f"{C}/people/{ids['ravi']}")).json()
    assert p["photo_file_id"] == max(ids_up)
    assert (await client.get(f"/api/v1/files/{p['photo_file_id']}/view")).status_code == 200
