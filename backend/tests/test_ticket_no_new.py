"""Migration 0060: no "New" ticket status any more (decided 13 Dec 2026, the Tasks & Track redesign).

New tickets start as Open; tickets that were New become Open; the saved settings lose New (and gain Open if a
super admin had removed it, so the moved tickets have a status that exists). Down puts New back in the list only.
"""

import importlib.util
from pathlib import Path

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine
from app.models.ticket import Ticket, TicketEvent, TicketSettings
from app.services import ticket_settings_service
from tests.conftest import HDR, login, make_user


def _migration():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0060_ticket_no_new.py"
    spec = importlib.util.spec_from_file_location("m0060", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def _run(step: str):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = _migration()

    def go(sync_conn):
        mod.op = Operations(MigrationContext.configure(sync_conn))
        getattr(mod, step)()

    async with engine.begin() as conn:
        await conn.run_sync(go)


async def _add(status: str, title: str = "Printer on floor two is jammed") -> int:
    async with AsyncSessionLocal() as db:
        t = Ticket(
            title=title,
            description="It stops.",
            status=status,
            severity="Low",
            kind="Task",
            project="HR_DESK",
        )
        db.add(t)
        await db.commit()
        return t.id


async def _statuses(statuses: list | None = None) -> list | None:
    """Sets (when given) and returns the saved status list of the settings row."""
    async with AsyncSessionLocal() as db:
        row = await ticket_settings_service.get_row(db)
        if statuses is not None:
            row.data = {**row.data, "statuses": statuses}
        await db.commit()
    async with AsyncSessionLocal() as db:
        return (await db.get(TicketSettings, 1)).data.get("statuses")


async def _status_of(tid: int) -> str:
    async with AsyncSessionLocal() as db:
        return (await db.get(Ticket, tid)).status


# ---------- Allowed: what the change should do ----------


async def test_a_new_ticket_starts_open(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    s = (await client.get("/api/v1/tickets/settings")).json()
    assert s["statuses"][0]["key"] == "Open" and "New" not in [x["key"] for x in s["statuses"]]
    body = {
        "title": "Printer on floor two is jammed",
        "description": "It stops after every page, every time today.",
        "severity": "Low",
        "kind": "Task",
        "project": "HR_DESK",
    }
    r = await client.post("/api/v1/tickets", json=body, headers=HDR)
    assert r.status_code in (200, 201), r.text
    assert r.json()["status"] == "Open"


async def test_new_tickets_become_open_and_the_others_stay(client):
    new, done, held = await _add("New"), await _add("Closed"), await _add("On hold")
    await _statuses(
        [
            {"key": "New", "done": False},
            {"key": "Open", "done": False},
            {"key": "On hold"},
            {"key": "Closed", "done": True},
        ]
    )
    await _run("upgrade")
    assert [await _status_of(t) for t in (new, done, held)] == ["Open", "Closed", "On hold"]
    assert await _statuses() == [
        {"key": "Open", "done": False},
        {"key": "On hold"},
        {"key": "Closed", "done": True},
    ]


async def test_open_is_added_when_the_super_admin_had_removed_it():
    new = await _add("New")
    await _statuses([{"key": "New", "done": False}, {"key": "Doing"}, {"key": "Done", "done": True}])
    await _run("upgrade")
    assert await _status_of(new) == "Open"
    assert await _statuses() == [
        {"key": "Open", "done": False},
        {"key": "Doing"},
        {"key": "Done", "done": True},
    ]


async def test_history_keeps_new():
    """An Activity line 'changed Status from New to Open' stays true: it was New then."""
    tid = await _add("New")
    async with AsyncSessionLocal() as db:
        db.add(TicketEvent(ticket_id=tid, kind="status", detail={"from": "New", "to": "In progress"}))
        await db.commit()
    await _run("upgrade")
    async with AsyncSessionLocal() as db:
        ev = (await db.scalars(select(TicketEvent).where(TicketEvent.ticket_id == tid))).all()
    assert ev[0].detail == {"from": "New", "to": "In progress"}


async def test_down_puts_new_back_in_the_list_only():
    tid = await _add("Open")
    await _statuses([{"key": "Open", "done": False}, {"key": "Closed", "done": True}])
    await _run("downgrade")
    assert (await _statuses())[0] == {"key": "New", "done": False}
    assert await _status_of(tid) == "Open"  # which tickets were New is not known
    await _run("downgrade")  # twice: New is not added again
    assert [s["key"] for s in await _statuses()].count("New") == 1


# ---------- Forbidden / odd input: what must not happen ----------


async def test_running_it_twice_changes_nothing_more():
    await _add("New")
    await _statuses([{"key": "New"}, {"key": "Open"}])
    await _run("upgrade")
    async with AsyncSessionLocal() as db:
        v1 = (await db.get(TicketSettings, 1)).version
    await _run("upgrade")
    async with AsyncSessionLocal() as db:
        row = await db.get(TicketSettings, 1)
    assert row.version == v1 and row.data["statuses"] == [{"key": "Open"}]  # nothing saved the second time


async def test_no_settings_row_and_odd_rows_are_left_alone():
    tid = await _add("New")
    await _run("upgrade")  # no row at all: only the tickets move
    assert await _status_of(tid) == "Open"
    async with AsyncSessionLocal() as db:
        assert await db.get(TicketSettings, 1) is None
    for odd in ("New", None, [None, 5, "New", {"key": "New"}]):
        async with AsyncSessionLocal() as db:
            row = await ticket_settings_service.get_row(db)
            row.data = {**row.data, "statuses": odd}
            await db.commit()
        await _run("upgrade")  # never fails on a hand-edited row
    assert await _statuses() == [
        None,
        5,
        "New",
        {"key": "Open", "done": False},
    ]  # the first entry the app uses


async def test_only_the_exact_word_new_moves():
    """'new' is New in other capitals (one name to the settings page): it moves. 'New ' and 'Newer' are other
    statuses (a super admin may have made them): they stay."""
    ids = [await _add(s) for s in ("new", "New ", "Newer", "New")]
    await _run("upgrade")
    assert [await _status_of(t) for t in ids] == ["Open", "New ", "Newer", "Open"]


async def test_a_deleted_ticket_that_was_new_moves_too():
    from datetime import datetime, timezone

    tid = await _add("New")
    async with AsyncSessionLocal() as db:
        (await db.get(Ticket, tid)).deleted_at = datetime.now(timezone.utc)
        await db.commit()
    await _run("upgrade")
    assert (
        await _status_of(tid) == "Open"
    )  # a restored ticket never comes back with a status that doesn't exist


async def test_open_moves_to_the_top_when_new_was_first():
    """New tickets start in the first status: after New goes, that must be Open, not a done status that came next."""
    await _statuses(
        [{"key": "New"}, {"key": "Resolved", "done": True}, {"key": "Open"}, {"key": "Closed", "done": True}]
    )
    await _run("upgrade")
    assert [s["key"] for s in await _statuses()] == ["Open", "Resolved", "Closed"]
    await _statuses([{"key": "New"}, {"key": "In progress"}, {"key": "Open"}])
    await _run("upgrade")
    assert [s["key"] for s in await _statuses()] == ["Open", "In progress"]


async def test_a_super_admins_order_stays_when_new_was_not_first():
    await _statuses([{"key": "Triage"}, {"key": "New"}, {"key": "Open"}, {"key": "Done", "done": True}])
    await _run("upgrade")
    assert [s["key"] for s in await _statuses()] == ["Triage", "Open", "Done"]


async def test_an_open_marked_done_is_never_the_start_or_the_target():
    """A super admin made Open a finished status: the New tickets go to the first unfinished one, which also
    becomes the start when New was first; Open keeps its done flag."""
    tid = await _add("New")
    await _statuses(
        [{"key": "New"}, {"key": "Open", "done": True}, {"key": "Doing"}, {"key": "Closed", "done": True}]
    )
    await _run("upgrade")
    assert await _status_of(tid) == "Doing"
    assert [(s["key"], s.get("done")) for s in await _statuses()] == [
        ("Doing", None),
        ("Open", True),
        ("Closed", True),
    ]


async def test_nothing_changes_when_no_status_is_unfinished():
    tid = await _add("New")
    odd = [{"key": "New"}, {"key": "Open", "done": True}, {"key": "Closed", "done": True}]
    await _statuses(odd)
    await _run("upgrade")
    assert (
        await _status_of(tid) == "New" and await _statuses() == odd
    )  # a super admin must fix the list first


async def test_a_missing_open_goes_where_new_was():
    await _statuses([{"key": "Triage"}, {"key": "New"}, {"key": "Doing"}, {"key": "Done", "done": True}])
    await _run("upgrade")
    assert [s["key"] for s in await _statuses()] == ["Triage", "Open", "Doing", "Done"]  # Triage still starts


async def test_first_means_the_first_entry_the_app_uses():
    """Broken entries before New don't count: New was still where tickets started, so Open takes that place."""
    await _statuses([None, {"key": "  "}, {"key": "New"}, {"key": "Resolved", "done": True}, {"key": "Open"}])
    await _run("upgrade")
    assert await _statuses() == [None, {"key": "  "}, {"key": "Open"}, {"key": "Resolved", "done": True}]


async def test_a_list_without_new_is_left_as_it_is():
    tid = await _add("New")  # a ticket left on New although the list no longer has it
    mine = [{"key": "Triage"}, {"key": "Doing"}, {"key": "Done", "done": True}]
    await _statuses(mine)
    await _run("upgrade")
    assert await _statuses() == mine  # no Open added, Triage still starts
    assert await _status_of(tid) == "Triage"  # the first unfinished status


async def test_a_new_marked_done_keeps_its_tickets_finished():
    tid = await _add("New")
    await _statuses([{"key": "Open"}, {"key": "New", "done": True}, {"key": "Closed", "done": True}])
    await _run("upgrade")
    assert await _status_of(tid) == "Closed"  # never reopened by the migration
    assert await _statuses() == [{"key": "Open"}, {"key": "Closed", "done": True}]


# ---------- Names with other capitals (the settings page treats "open" and "Open" as one name) ----------


async def test_a_saved_lower_case_open_is_used_not_doubled(client):
    """A super admin saved "open": no second "Open" is added (the settings page would refuse every save then), and
    the New tickets move to "open" exactly as saved."""
    from tests.test_tickets_settings import body, boss, save

    tid = await _add("New")
    await _statuses([{"key": "New"}, {"key": "open"}, {"key": "Closed", "done": True}])
    await _run("upgrade")
    assert [s["key"] for s in await _statuses()] == ["open", "Closed"]
    assert await _status_of(tid) == "open"
    cur = await boss(client)
    assert (await save(client, body(cur, prefix="Z-"))).status_code == 200  # the page still saves


async def test_a_saved_upper_case_new_is_new(client):
    """A list saying "NEW": it is New; tickets on "NEW" or "New" both move (one name to the settings page)."""
    on_new, other = await _add("NEW"), await _add("New")
    await _statuses([{"key": "NEW"}, {"key": "Open"}, {"key": "Closed", "done": True}])
    await _run("upgrade")
    assert [s["key"] for s in await _statuses()] == ["Open", "Closed"]
    assert await _status_of(on_new) == "Open"
    assert await _status_of(other) == "Open"
