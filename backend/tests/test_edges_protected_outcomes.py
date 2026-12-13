"""Edge cases for protected permissions (plan F) and outcomes (plan C step 1): odd keys, repeats, blank fields."""

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.batch import BuyerRecord
from app.services import assign_service
from tests.conftest import HDR, login, make_user
from tests.test_job_fixes import _setup
from tests.test_roles import SUPER, person


# ---------- Protected list ----------
@pytest.mark.parametrize("key", ["JOBS.MANAGE", "jobs manage", "jobs.manage;drop", "x" * 61])
async def test_odd_keys_never_reach_the_list(client, key):
    await person(SUPER, "Super admin")
    await login(client, SUPER)
    r = await client.put(f"/api/v1/admin/protected-permissions/{key}", json={"protected": True}, headers=HDR)
    assert r.status_code in (404, 422)


async def test_protecting_twice_writes_one_audit_line(client):
    await person(SUPER, "Super admin")
    await login(client, SUPER)
    for _ in range(2):
        r = await client.put(
            "/api/v1/admin/protected-permissions/catalog.edit", json={"protected": True}, headers=HDR
        )
        assert r.status_code == 200
    async with AsyncSessionLocal() as db:
        n = (
            await db.scalars(select(AuditLog).where(AuditLog.action == "permissions.protected_changed"))
        ).all()
    assert len(n) == 1


@pytest.mark.parametrize(
    "body", [{}, {"protected": "maybe"}, {"protected": None}]
)  # "yes"/"no" pass as true/false (pydantic)
async def test_the_switch_needs_a_real_yes_or_no(client, body):
    await person(SUPER, "Super admin")
    await login(client, SUPER)
    r = await client.put("/api/v1/admin/protected-permissions/catalog.edit", json=body, headers=HDR)
    assert r.status_code == 422


# ---------- Outcomes ----------
@pytest.mark.parametrize("bad", [" spam ", "SPAM", "spam;", "a" * 41])
async def test_a_result_must_be_exactly_from_the_list(client, bad):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    rec = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"][0]
    r = await client.patch(
        f"/api/v1/assign/records/{rec['id']}",
        json={"status": "done", "outcome": "", "result": bad},
        headers=HDR,
    )
    assert r.status_code == 422


async def test_rows_with_no_email_and_no_phone_are_never_taken_for_leads(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    async with AsyncSessionLocal() as db:  # a lead with nothing to match on
        db.add(
            Lead(name="x", source="koko", status="new", consent=True, consent_at=datetime.now(timezone.utc))
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = "Company,Email,Phone,Category\nBlank Co,,,coffee\nShort Co,,123,coffee\n"
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.json()["added"] == 2


async def test_the_outcome_list_has_no_duplicates_and_every_kind_is_known(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    rows = (await client.get("/api/v1/employee/outcomes")).json()
    keys = [r["key"] for r in rows]
    assert len(keys) == len(set(keys)) and {r["kind"] for r in rows} == {"worked", "waste"}
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(BuyerRecord))).all() == []
