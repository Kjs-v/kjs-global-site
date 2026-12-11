"""Tickets, step 7a: the super admin saves the ticket settings (Settings > Ticket settings)."""

import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from tests.conftest import HDR, login, make_user
from tests.test_tickets_foundation import person
from tests.test_tickets_list import T, raise_, uid

S = f"{T}/settings"


async def boss(client) -> dict:
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")
    return (await client.get(S)).json()


def body(cur: dict, **change) -> dict:
    keep = ("version", "prefix", "terms", "statuses", "severities", "types", "projects", "hidden_tabs")
    out = {k: cur[k] for k in keep} | {
        "auto_assign": cur["auto_assign"],
        "p1_alert_user_ids": cur["p1_alert_user_ids"],
        "report": cur["report"],
    }
    return out | change


async def save(client, data: dict):
    return await client.put(S, json=data, headers=HDR)


async def test_only_the_super_admin_saves(client):
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    await login(client, "e@kjsindia.com")
    cur = (await client.get(S)).json()
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        assert (await save(client, body(cur))).status_code == 403, who
    cur = await boss(client)
    r = await save(client, body(cur, prefix="TCK-", terms={"Severity": "Priority"}))
    assert r.status_code == 200, r.text
    assert r.json()["prefix"] == "TCK-" and r.json()["terms"] == {"Severity": "Priority"}
    assert r.json()["version"] == cur["version"] + 1
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(AuditLog).where(AuditLog.action == "ticket_settings.update"))).first()
    t = await raise_(client)
    assert t["label"].startswith("TCK-")


async def test_a_stale_version_is_refused(client):
    cur = await boss(client)
    assert (await save(client, body(cur, prefix="A-"))).status_code == 200
    r = await save(client, body(cur, prefix="B-"))  # still the old version
    assert r.status_code == 409 and r.json()["code"] == "settings_changed"


async def test_two_saves_at_once_one_wins(client):
    cur = await boss(client)
    rs = await asyncio.gather(save(client, body(cur, prefix="A-")), save(client, body(cur, prefix="B-")))
    assert sorted(r.status_code for r in rs) == [200, 409]


async def test_in_use_values_cant_be_removed_but_renamed_can(client):
    cur = await boss(client)
    await raise_(client, severity="Low", kind="Bug", project="FACTORY_IT", sub_project="Network")
    sev = [s for s in cur["severities"] if s["key"] != "Low"]
    r = await save(client, body(cur, severities=sev))
    assert r.status_code == 409 and r.json()["details"] == {"severities": ["Low"]}, r.text
    projects = [p if p["key"] != "FACTORY_IT" else {**p, "subs": ["Laptops"]} for p in cur["projects"]]
    r = await save(client, body(cur, projects=projects))
    assert r.status_code == 409 and r.json()["details"] == {"sub_projects": ["FACTORY_IT / Network"]}
    await raise_(client, kind="Task")
    r = await save(client, body(cur, types=[t for t in cur["types"] if t["key"] != "Task"]))
    assert r.status_code == 409 and r.json()["details"] == {"types": ["Task"]}
    r = await save(client, body(cur, types=[t for t in cur["types"] if t["key"] != "Bug"]))
    assert r.status_code == 422  # Report a problem tickets use it: pick another type there first
    # Not used: removable. Renaming what it shows as: always fine
    r = await save(
        client, body(cur, types=[t for t in cur["types"] if t["key"] != "Change"], terms={"Low": "P4"})
    )
    assert r.status_code == 200, r.text


async def test_broken_lists_are_refused(client):
    cur = await boss(client)
    st = cur["statuses"]
    cases = [
        {"statuses": []},
        {"statuses": [{"key": "Done", "done": True}] + st},  # first status finished
        {"statuses": [{**s, "done": False} for s in st]},  # nothing finishes a ticket
        {"types": cur["types"] + [{"key": " incident "}]},  # twice (any case, spaces)
        {"types": [{"key": "   "}]},
        {"types": [{"key": "x" * 41}]},  # word_max 40
        {"types": [{"key": f"T{i}"} for i in range(31)]},  # list_items_max 30
        {"prefix": "   "},
        {"prefix": "TOO LONG"},
        {"prefix": "X" * 13},
        {"report": {**cur["report"], "kind": "Nope"}},
        {"terms": {"Severity": ""}},
    ]
    for change in cases:
        r = await save(client, body(cur, **change))
        assert r.status_code == 422, (change, r.status_code, r.text)
    shape = [
        {"version": "1"},
        {"version": True},
        {"auto_assign": {"enabled": "yes", "after_minutes": 30}},
        {"auto_assign": {"enabled": True, "after_minutes": 0}},
        {"auto_assign": {"enabled": True, "after_minutes": 10081}},
        {"hidden_tabs": ["Details"]},
        {"severities": [{**cur["severities"][0], "resolve_hours": -1}]},
        {"severities": [{**cur["severities"][0], "p1": "true"}]},
        {"p1_alert_user_ids": [True]},
        {"extra": 1},
    ]
    for change in shape:
        assert (await save(client, body(cur, **change))).status_code == 422, change
    assert (await client.get(S)).json()["version"] == cur["version"]  # nothing saved


async def test_saved_values_are_cleaned_and_people_picked(client):
    cur = await boss(client)
    await make_user("oncall@kjsindia.com")
    oc = await uid("oncall@kjsindia.com")
    r = await save(
        client,
        body(
            cur,
            prefix=" T- ",
            types=[{"key": "  Bug   report "}, {"key": "Task"}],
            terms={" Severity ": " Priority ", "Same": "Same"},
            hidden_tabs=["Links", "Links"],
            p1_alert_user_ids=[oc, oc],
            report={**cur["report"], "kind": "Bug report", "assignee_ids": [oc]},
            auto_assign={"enabled": False, "after_minutes": 45},
        ),
    )
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["prefix"] == "T-" and [t["key"] for t in got["types"]] == ["Bug report", "Task"]
    assert got["terms"] == {"Severity": "Priority"} and got["hidden_tabs"] == ["Links"]
    assert got["p1_alert_user_ids"] == [oc] and got["auto_assign"] == {"enabled": False, "after_minutes": 45}


async def test_a_person_who_left_never_blocks_a_save(client):
    cur = await boss(client)
    await make_user("gone@kjsindia.com")
    gone = await uid("gone@kjsindia.com")
    r = await save(
        client, body(cur, p1_alert_user_ids=[gone], report={**cur["report"], "assignee_ids": [gone]})
    )
    assert r.status_code == 200
    from app.models.user import User

    async with AsyncSessionLocal() as db:
        (await db.get(User, gone)).status = "disabled"
        await db.commit()
    cur = r.json()
    r = await save(client, body(cur, prefix="NEW-"))
    assert r.status_code == 200, r.text
    assert r.json()["p1_alert_user_ids"] == [] and r.json()["report"]["assignee_ids"] == []


async def test_finished_cant_flip_on_a_status_in_use(client):
    cur = await boss(client)
    t = await raise_(client)
    await client.patch(f"{T}/{t['id']}", json={"reason": "done", "status": "Resolved"}, headers=HDR)
    st = [{**s, "done": False} if s["key"] == "Resolved" else s for s in cur["statuses"]]
    r = await save(client, body(cur, statuses=st))
    assert r.status_code == 409 and r.json()["details"] == {"finished": ["Resolved"]}, r.text
    st = [{**s, "done": True} if s["key"] == "On hold" else s for s in cur["statuses"]]  # unused: fine
    st += [{"key": "Parked", "done": True}]  # a new one: fine
    assert (await save(client, body(cur, statuses=st))).status_code == 200


async def test_prefix_rules(client):
    cur = await boss(client)
    for bad in ("1", "K1", "#", "KJS#", "-KJS", "K J"):
        assert (await save(client, body(cur, prefix=bad))).status_code == 422, bad
    r = await save(client, body(cur, prefix="T"))
    assert r.status_code == 200 and r.json()["prefix"] == "T"


async def test_hours_are_strict_and_a_hand_edited_row_can_still_be_saved(client):
    cur = await boss(client)
    for bad in (True, "5"):
        sev = [{**cur["severities"][0], "resolve_hours": bad}] + cur["severities"][1:]
        assert (await save(client, body(cur, severities=sev))).status_code == 422, bad
    sev = [{**cur["severities"][0], "resolve_hours": 5}] + cur["severities"][1:]
    assert (await save(client, body(cur, severities=sev))).status_code == 200
    from app.services import ticket_settings_service

    async with AsyncSessionLocal() as db:  # a row edited by hand: flags missing, an odd tab
        row = await ticket_settings_service.get_row(db)
        row.data = {
            **row.data,
            "statuses": [{"key": "New"}, {"key": "Done", "done": True}] + row.data["statuses"][1:],
            "hidden_tabs": ["Details", "Nope", "Links", {"x": 1}, [2]],
        }
        await db.commit()
    cur = (await client.get(S)).json()
    assert cur["statuses"][0] == {"key": "New", "done": False} and cur["hidden_tabs"] == ["Links"]
    assert (await save(client, body(cur))).status_code == 200


async def test_old_long_names_pass_and_report_picks_are_cleaned_like_the_list(client, monkeypatch):
    cur = await boss(client)
    long = "L" * 45  # longer than word_max 40, saved before a limit was lowered
    from app.services import ticket_settings_service

    async with AsyncSessionLocal() as db:
        row = await ticket_settings_service.get_row(db)
        row.data = {**row.data, "types": row.data["types"] + [{"key": long}]}
        await db.commit()
    cur = (await client.get(S)).json()
    assert (await save(client, body(cur, prefix="OK-"))).status_code == 200  # kept as it is
    cur = (await client.get(S)).json()
    r = await save(client, body(cur, types=cur["types"] + [{"key": "N" * 45}]))
    assert r.status_code == 422  # a new one still follows the limit
    r = await save(
        client,
        body(cur, types=cur["types"] + [{"key": "  Defect "}], report={**cur["report"], "kind": "  Defect "}),
    )
    assert r.status_code == 200, r.text
    assert r.json()["report"]["kind"] == "Defect"


async def test_a_ticket_raised_while_its_value_is_removed_blocks_the_removal(client):
    import asyncio

    cur = await boss(client)
    # Many raises with Low racing one save that drops Low: either the save refuses (409) or no ticket has Low
    rs = await asyncio.gather(
        *[raise_(client, severity="Low") for _ in range(3)],
        save(client, body(cur, severities=[s for s in cur["severities"] if s["key"] != "Low"])),
        return_exceptions=True,
    )
    from app.models.ticket import Ticket

    async with AsyncSessionLocal() as db:
        lows = (await db.scalars(select(Ticket).where(Ticket.severity == "Low"))).all()
    keys = [s["key"] for s in (await client.get(S)).json()["severities"]]
    assert not lows or "Low" in keys, (rs[-1], len(lows), keys)


async def test_a_comma_in_a_sub_project_is_refused_and_old_renames_pass(client):
    cur = await boss(client)
    projects = [
        {**p, "subs": p["subs"] + ["Leads, CRM"]} if p["key"] == "WEBSITE" else p for p in cur["projects"]
    ]
    assert (await save(client, body(cur, projects=projects))).status_code == 422
    from app.services import ticket_settings_service

    async with AsyncSessionLocal() as db:
        row = await ticket_settings_service.get_row(db)
        row.data = {**row.data, "terms": {"Severity": "P" * 50}}  # saved when the limit was higher
        await db.commit()
    cur = (await client.get(S)).json()
    assert (await save(client, body(cur, prefix="Z-"))).status_code == 200


async def test_a_lowered_list_limit_only_stops_growth(client, monkeypatch):
    cur = await boss(client)
    from app.core.config import ini

    monkeypatch.setenv("KJS__TICKETS__LIST_ITEMS_MAX", "5")
    ini.reload_now()
    assert len(cur["types"]) == 5 and len(cur["statuses"]) == 7  # statuses already over the new limit
    assert (await save(client, body(cur, prefix="Q-"))).status_code == 200
    cur = (await client.get(S)).json()
    assert (
        await save(client, body(cur, statuses=cur["statuses"] + [{"key": "More", "done": False}]))
    ).status_code == 422
