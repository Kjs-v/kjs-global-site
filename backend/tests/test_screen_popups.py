"""Office TV screen, step 4b: pop-ups (a PC locked, a P1 ticket, the website or the portal down and back up):
where they come from, no repeats, kinds switched off, hidden people, old news, and the site check."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import func, select, update

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.models.screen import ScreenEvent
from app.services import screen_data, screen_events_service
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person
from tests.helpers.tickets_list import raise_

P = "/api/v1/screen"
FEED_KEY = "k" * 40
PUSH = "/api/v1/integrations/monitoring/api/monitoring/push"


@pytest.fixture(autouse=True)
def screen_on(monkeypatch):
    for area in ("SCREEN", "TICKETS", "ATTENDANCE", "MONITORING"):
        monkeypatch.setenv(f"KJS__MODULES__{area}", "on")
    ini.reload_now()
    screen_data.clear_cache()
    screen_events_service._state.clear()
    screen_events_service._checked_at = 0.0
    monkeypatch.setattr(settings, "MONITORING_FEED_KEY", FEED_KEY)
    yield
    for area in ("SCREEN", "TICKETS", "ATTENDANCE", "MONITORING"):
        monkeypatch.delenv(f"KJS__MODULES__{area}", raising=False)
    ini.reload_now()


async def _super(client):
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")


async def _start(client) -> int:
    r = await client.get(f"{P}/popups")
    assert r.status_code == 200 and r.json()["popups"] == []  # a TV just opened: no old news
    return r.json()["last_id"]


async def _popups(client, after: int) -> list[dict]:
    r = await client.get(f"{P}/popups", params={"after": after})
    assert r.status_code == 200, r.text
    return r.json()["popups"]


def _lock(id_: int, kind: str, user) -> dict:
    return {"id": id_, "type": kind, "employee_id": str(user.id), "name": user.name, "data": {}}


async def _push(client, *alerts) -> None:
    r = await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json={"alerts": list(alerts)})
    assert r.status_code == 200, r.text


async def _set(client, **change) -> None:
    s = (await client.get(f"{P}/settings")).json()
    for k, v in change.items():
        s[k] = s[k] | v if isinstance(v, dict) else v
    assert (await client.put(f"{P}/settings", json=s, headers=HDR)).status_code == 200


# ---------- Who may ----------


async def test_staff_and_strangers_get_no_popups(client):
    assert (await client.get(f"{P}/popups")).status_code == 401
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    assert (await client.get(f"{P}/popups", params={"after": 0})).status_code == 401


# ---------- PC locked (monitoring) ----------


async def test_a_pc_locked_shows_once_with_the_name(client):
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    start = await _start(client)
    for _ in range(2):  # a retry, or the push and the catch-up job: one pop-up
        await _push(client, _lock(7, "lock.requested", ravi))
    await _push(client, _lock(8, "lock.escalated", ravi))  # the same lock, still waiting: no second pop-up
    got = await _popups(client, start)
    assert [(p["kind"], p["title"], p["text"]) for p in got] == [
        ("pc_locked", "PC locked", "ravi's laptop is locked")
    ]
    again = await _popups(client, got[-1]["id"])
    assert [p["id"] for p in again] == [
        got[-1]["id"]
    ]  # sent again for a short while: the TV skips ids it showed


async def test_a_hidden_person_is_never_named(client):
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    body = {"people": [{"user_id": ravi.id, "show": False, "show_work": False}]}
    assert (await client.put(f"{P}/people", json=body, headers=HDR)).status_code == 200
    start = await _start(client)
    await _push(client, _lock(9, "lock.requested", ravi))
    r = await client.get(f"{P}/popups", params={"after": start})
    assert r.json()["popups"][0]["text"] == "A laptop is locked" and "ravi" not in r.text


async def test_a_lock_by_an_admin_names_nobody(client):
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    start = await _start(client)
    await _push(client, _lock(10, "lock.requested", ravi) | {"data": {"kind": "admin"}})
    r = await client.get(f"{P}/popups", params={"after": start})
    assert r.json()["popups"][0]["text"] == "A laptop is locked" and "ravi" not in r.text


# ---------- P1 ----------


async def test_a_p1_ticket_shows_with_its_title_only_when_details_are_on(client):
    await _super(client)
    start = await _start(client)
    t = await raise_(client, severity="Critical", title="Packing line stopped completely")
    got = await _popups(client, start)
    assert got[0]["kind"] == "p1" and got[0]["title"] == "P1 ticket raised"
    assert got[0]["text"] == f"KJS-{t['number']}: Packing line stopped completely"
    await _set(client, panel={"details": False})
    r = await client.get(f"{P}/popups", params={"after": start})
    assert r.json()["popups"][0]["text"] == f"KJS-{t['number']}" and "Packing" not in r.text


async def test_a_medium_ticket_is_no_popup(client):
    await _super(client)
    start = await _start(client)
    await raise_(client, severity="Medium")
    assert await _popups(client, start) == []


# ---------- Kinds switched off, old news ----------


async def test_a_kind_switched_off_is_not_sent(client):
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    start = await _start(client)
    await _set(client, popups={"pc_locked": False})
    await _push(client, _lock(11, "lock.requested", ravi))
    await raise_(client, severity="Critical")
    assert [p["kind"] for p in await _popups(client, start)] == ["p1"]


async def test_a_tv_back_after_a_while_skips_old_popups(client):
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    start = await _start(client)
    await _push(client, _lock(12, "lock.requested", ravi))
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ScreenEvent).values(created_at=datetime.now(timezone.utc) - timedelta(minutes=11))
        )
        await db.commit()
    assert await _popups(client, start) == []


async def test_the_answer_says_how_long_to_show_each(client):
    await _super(client)
    await _set(client, popup_seconds=8)
    assert (await client.get(f"{P}/popups", params={"after": 0})).json()["popup_seconds"] == 8


# ---------- Website and portal check ----------


def _site(results: list[bool]):
    """A fake website: each check answers from the list (True = 200, False = timeout)."""
    calls = iter(results)

    def handler(request: httpx.Request) -> httpx.Response:
        if next(calls):
            return httpx.Response(200)
        raise httpx.ConnectTimeout("no answer", request=request)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def _check(results: list[bool]) -> dict:
    """One check of both sites (website, then portal)."""
    screen_events_service._checked_at = 0.0
    async with AsyncSessionLocal() as db:
        return await screen_events_service.site_check(db, client=_site(results))


async def test_one_slow_answer_is_not_an_outage_two_are_and_back_up_once(client):
    await _super(client)
    start = await _start(client)
    assert (await _check([False, True]))["changed"] == []  # one failure: nothing yet
    assert (await _check([False, True]))["changed"] == ["website"]  # two in a row: down
    assert (await _check([False, True]))["changed"] == []  # still down: no repeat
    assert (await _check([True, True]))["changed"] == ["website"]  # back up
    got = await _popups(client, start)
    assert [(p["kind"], p["title"]) for p in got] == [
        ("site_down", "Website down"),
        ("site_up", "Website back up"),
    ]


async def test_the_portal_is_checked_too(client):
    await _super(client)
    start = await _start(client)
    await _check([True, False])
    await _check([True, False])
    assert [p["title"] for p in await _popups(client, start)] == ["Portal down"]


async def test_checks_wait_for_site_check_seconds():
    await _check([True, True])
    async with AsyncSessionLocal() as db:
        assert (await screen_events_service.site_check(db, client=_site([]))) == {"skipped": "not yet"}


async def test_old_popups_are_deleted():
    async with AsyncSessionLocal() as db:
        db.add(
            ScreenEvent(
                kind="p1", source=None, data={}, created_at=datetime.now(timezone.utc) - timedelta(days=8)
            )
        )
        await db.commit()
    await _check([True, True])
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(ScreenEvent)) == 0


# ---------- Review fixes ----------


async def test_a_burst_is_shown_in_turns_never_cut(client):
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    start = await _start(client)
    await _push(client, *[_lock(100 + i, "lock.requested", ravi) for i in range(25)])
    r = (await client.get(f"{P}/popups", params={"after": start})).json()
    assert len(r["popups"]) == 20 and r["last_id"] == r["popups"][-1]["id"]
    rest = (await client.get(f"{P}/popups", params={"after": r["last_id"]})).json()["popups"]
    new = [p for p in rest if p["id"] > r["last_id"]]
    assert len(new) == 5


async def test_a_popup_committed_late_is_still_sent(client):
    """The TV already moved past its id (a higher one committed first): it comes again in the overlap."""
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    await _push(client, _lock(200, "lock.requested", ravi))
    async with AsyncSessionLocal() as db:
        late = await db.scalar(select(ScreenEvent.id))
    assert [p["id"] for p in await _popups(client, late + 5)] == [late]


async def test_an_old_lock_found_late_is_not_fresh_news(client):
    await _super(client)
    ravi = await make_user("ravi@kjsindia.com")
    start = await _start(client)
    old = _lock(300, "lock.requested", ravi) | {
        "created_at": (datetime.now(timezone.utc) - timedelta(minutes=55)).isoformat()
    }
    await _push(client, old)
    assert await _popups(client, start) == []


async def test_after_a_restart_a_site_that_was_down_still_gets_back_up(client):
    await _super(client)
    start = await _start(client)
    await _check([False, True])
    await _check([False, True])  # down
    screen_events_service._state.clear()  # the server restarted
    await _check([True, True])
    assert [p["title"] for p in await _popups(client, start)] == ["Website down", "Website back up"]
