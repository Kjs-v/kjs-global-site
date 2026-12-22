"""Documents of a leave request: the employee, the manager who decides and HR may open them, nobody else; and nothing
about them (not even the file's name) shows anywhere else."""

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.file import StoredFile
from app.models.leave_ledger import LeaveType
from app.models.notification import Notification
from tests.conftest import HDR, login, make_user
from tests.helpers.files import PDF
from tests.helpers.leave import A, ask, send, team

SECRET = ("cancer-report.pdf", *PDF[1:])


@pytest.fixture
async def leave(client):
    await team()
    await make_user("files@kjsindia.com", permissions=["leads.view", "files.approve", "attendance.manage"])
    return await ask(client)


async def _add(client, who, leave, file=SECRET):
    await login(client, f"{who}@kjsindia.com")
    return await client.post(f"{A}/leaves/{leave}/documents", files={"file": file}, headers=HDR)


async def _open(client, who, leave, file_id) -> tuple[int, int]:
    """(the list, the file itself)."""
    await login(client, f"{who}@kjsindia.com")
    listed = await client.get(f"/api/v1/files?owner_type=leave&owner_id={leave}")
    return listed.status_code, (await client.get(f"/api/v1/files/{file_id}/view")).status_code


async def test_who_may_open_it(client, leave):
    r = await _add(client, "amy", leave)
    assert r.status_code == 201, r.text
    f = r.json()["id"]
    for who in ("amy", "mia", "hr"):
        assert await _open(client, who, leave, f) == (200, 200), who
    for who in ("zed", "files"):  # a colleague, and someone who approves deletes and sees attendance
        assert await _open(client, who, leave, f) == (403, 404), who
    # Decided by mia: she may still look at what she decided on
    await send(client, "mia", f"/approvals/{leave}", {"approve": True, "step": "manager"})
    assert await _open(client, "mia", leave, f) == (200, 200)


async def test_the_files_name_shows_nowhere(client, leave):
    r = await _add(client, "amy", leave)
    assert r.json()["name"] == "Document 1.pdf"
    async with AsyncSessionLocal() as db:
        seen = [
            *[(n.title, n.body) for n in await db.scalars(select(Notification))],
            *[(x.before, x.after) for x in await db.scalars(select(AuditLog))],
            *[(x.name, x.key) for x in await db.scalars(select(StoredFile))],
        ]
    assert "cancer" not in str(seen)


async def test_the_general_file_routes_take_no_leave_document(client, leave):
    f = (await _add(client, "amy", leave)).json()["id"]
    form = {"owner_type": "leave", "owner_id": str(leave)}
    r = await client.post("/api/v1/files", data=form, files={"file": SECRET}, headers=HDR)
    assert r.status_code == 403
    r = await client.post(f"/api/v1/files/{f}/delete-request", json={"reason": "Wrong file"}, headers=HDR)
    assert r.status_code == 403  # it would ring everyone who approves deletes


async def test_only_mine_and_only_while_it_makes_sense(client, leave):
    assert (await _add(client, "zed", leave)).status_code == 404
    assert (await _add(client, "mia", leave)).status_code == 404
    await send(client, "amy", f"/{leave}/cancel")
    assert (await _add(client, "amy", leave)).status_code == 409


async def test_removing_it(client, leave):
    f = (await _add(client, "amy", leave)).json()["id"]
    url = f"{A}/leaves/{leave}/documents/{f}"
    await login(client, "zed@kjsindia.com")
    assert (await client.delete(url, headers=HDR)).status_code == 404
    await login(client, "amy@kjsindia.com")
    assert (await client.delete(url, headers=HDR)).status_code == 204
    assert (await client.delete(url, headers=HDR)).status_code == 404  # a second click
    assert await _open(client, "amy", leave, f) == (200, 404)


async def test_a_decided_request_keeps_its_documents(client, leave):
    f = (await _add(client, "amy", leave)).json()["id"]
    no = {"approve": False, "step": "manager", "rejection_reason": "No cover"}
    await send(client, "mia", f"/approvals/{leave}", no)
    await login(client, "amy@kjsindia.com")
    assert (await client.delete(f"{A}/leaves/{leave}/documents/{f}", headers=HDR)).status_code == 409


async def test_kinds_and_number_of_files(client, leave):
    r = await _add(client, "amy", leave, ("notes.txt", b"hello", "text/plain"))
    assert r.status_code == 422 and r.json()["code"] == "file_type"
    assert (await _add(client, "amy", leave, ("noextension", b"hello", "text/plain"))).status_code == 422
    for _ in range(5):
        assert (await _add(client, "amy", leave)).status_code == 201
    assert (await _add(client, "amy", leave)).json()["code"] == "too_many"


async def test_a_strange_owner_id_is_refused(client, leave):
    await login(client, "hr@kjsindia.com")
    for bad in ("x", "-1", "1e3", "99999999999", "\u0661"):
        r = await client.get("/api/v1/files", params={"owner_type": "leave", "owner_id": bad})
        assert r.status_code == 403, bad


async def test_the_forms_types_are_the_ones_i_may_use(client, leave):
    async with AsyncSessionLocal() as db:
        for code, field, value in (
            ("sick", "archived", True),
            ("earned", "min_service_months", 600),
            ("casual", "needs_document", True),
        ):
            setattr(await db.scalar(select(LeaveType).where(LeaveType.code == code)), field, value)
        await db.commit()
    await login(client, "amy@kjsindia.com")
    got = {t["code"]: t["needs_document"] for t in (await client.get(f"{A}/leave-types")).json()}
    assert got == {"casual": True, "unpaid": False}
    mine = (await client.get(f"{A}/leaves")).json()[0]
    assert (mine["needs_document"], mine["documents"]) == (True, 0)
