"""Tickets, step 7b: Report a problem raises a ticket with the super admin's values, given to their people."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.complaint import Complaint
from tests.conftest import HDR, login, make_user, signed_in
from tests.helpers.complaints import GOOD, PNG
from tests.helpers.tickets_list import T, uid
from tests.helpers.tickets_sla import kinds, settings


async def test_report_a_problem_raises_a_ticket_for_the_picked_people(client):
    await make_user("e@kjsindia.com")
    await make_user("dev@kjsindia.com")
    await settings(
        {
            "report": {
                "assignee_ids": [await uid("dev@kjsindia.com")],
                "kind": "Bug",
                "project": "WEBSITE",
                "severity": "High",
            }
        }
    )
    await login(client, "e@kjsindia.com")
    r = await client.post("/api/v1/complaints", json=GOOD, headers=HDR)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["ticket"] is True and out["label"].startswith("KJS-")
    t = (await client.get(f"{T}/{out['id']}")).json()
    assert (t["title"], t["kind"], t["project"], t["severity"], t["source"]) == (
        GOOD["title"],
        "Bug",
        "WEBSITE",
        "High",
        "report",
    )
    # The report's people are members, nobody is the assignee: one of them takes it (decided 17 Dec)
    assert [p["id"] for p in t["members"]] == [await uid("dev@kjsindia.com")] and t["assignee"] is None
    assert "sent with Report a problem from /employee/internal-leads" in t["description"]
    assert "ticket.assigned" in await kinds("dev@kjsindia.com")
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(Complaint))).all() == []  # no old complaint any more
    # The screenshot goes on the ticket's Files
    up = await client.post(
        "/api/v1/files",
        data={"owner_type": "ticket", "owner_id": str(out["id"])},
        files={"file": PNG},
        headers=HDR,
    )
    assert up.status_code == 201, up.text


async def test_nobody_picked_it_waits_unassigned_and_rules_still_apply(client):
    await signed_in(client, "e@kjsindia.com")
    r = await client.post("/api/v1/complaints", json=GOOD, headers=HDR)
    assert r.status_code == 201
    got = (await client.get(f"{T}/{r.json()['id']}")).json()
    assert got["members"] == [] and got["assignee"] is None
    assert (
        await client.post("/api/v1/complaints", json=GOOD | {"title": "Too short"}, headers=HDR)
    ).status_code == 422
    assert (
        await client.post("/api/v1/complaints", json=GOOD | {"page_path": "//x.com"}, headers=HDR)
    ).status_code == 422


async def test_a_person_who_left_or_a_value_gone_never_breaks_a_report(client):
    await make_user("e@kjsindia.com")
    await make_user("gone@kjsindia.com", status="disabled")
    await settings(
        {
            "report": {
                "assignee_ids": [await uid("gone@kjsindia.com")],
                "kind": "NoSuchType",
                "project": "NoSuchProject",
                "severity": "NoSuchSeverity",
            }
        }
    )
    await login(client, "e@kjsindia.com")
    r = await client.post("/api/v1/complaints", json=GOOD, headers=HDR)
    assert r.status_code == 201, r.text
    t = (await client.get(f"{T}/{r.json()['id']}")).json()
    assert (
        t["members"] == []
        and t["assignee"] is None
        and (t["kind"], t["project"], t["severity"])
        == (
            "Incident",
            "EMP_PORTAL",
            "Critical",
        )
    )


async def test_with_nobody_picked_the_admins_hear_about_it(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "e@kjsindia.com")
    assert (await client.post("/api/v1/complaints", json=GOOD, headers=HDR)).status_code == 201
    assert "ticket.report" in await kinds("boss@kjsindia.com")


async def test_settings_that_cant_make_a_ticket_save_a_complaint_and_the_reporter_alone_is_not_enough(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    from app.services import ticket_settings_service

    async with AsyncSessionLocal() as db:  # a hand-edited row with no projects at all
        row = await ticket_settings_service.get_row(db)
        row.data = {**row.data, "projects": []}
        await db.commit()
    await login(client, "e@kjsindia.com")
    r = await client.post("/api/v1/complaints", json=GOOD, headers=HDR)
    assert r.status_code == 201, r.text
    assert "ticket" not in r.json()
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(Complaint))).all()) == 1  # kept, not lost
        row = await ticket_settings_service.get_row(db)
        row.data = {**row.data, "projects": [{"key": "EMP_PORTAL", "subs": []}]}
        await db.commit()
    await settings(
        {
            "report": {
                "assignee_ids": [await uid("e@kjsindia.com")],
                "kind": "Bug",
                "project": "EMP_PORTAL",
                "severity": "Medium",
            }
        }
    )
    assert (await client.post("/api/v1/complaints", json=GOOD, headers=HDR)).status_code == 201
    assert "ticket.report" in await kinds("boss@kjsindia.com")  # the reporter was the only one picked


async def test_report_bells_carry_no_text_and_approvers_hear(client):
    await make_user("e@kjsindia.com")
    await make_user("hr@kjsindia.com", permissions=["staff.approve"])
    await login(client, "e@kjsindia.com")
    assert (await client.post("/api/v1/complaints", json=GOOD, headers=HDR)).status_code == 201
    from app.models.notification import Notification

    async with AsyncSessionLocal() as db:
        n = (
            await db.scalars(select(Notification).where(Notification.user_id == await uid("hr@kjsindia.com")))
        ).one()
    assert n.kind == "ticket.report" and "Excel" not in n.body


async def test_a_p1_report_alert_carries_no_title_or_text(client):
    await make_user("e@kjsindia.com")
    await make_user("boss@kjsindia.com", role="admin")
    await settings(
        {"report": {"assignee_ids": [], "kind": "Bug", "project": "EMP_PORTAL", "severity": "Critical"}}
    )
    await login(client, "e@kjsindia.com")
    assert (await client.post("/api/v1/complaints", json=GOOD, headers=HDR)).status_code == 201
    from app.models.notification import Notification

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(Notification).where(Notification.user_id == await uid("boss@kjsindia.com"))
            )
        ).all()
    assert {n.kind for n in rows} >= {"ticket.p1"}
    for n in rows:
        assert "Import" not in n.title and "Excel" not in n.body, (n.title, n.body)
