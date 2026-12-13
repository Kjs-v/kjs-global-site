"""Employee Monitoring, Team today (GET /monitoring/team): our data joined with the monitoring server's."""

from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.models.lead import Lead, LeadNote
from app.models.task import Task
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service
from app.services import monitoring_link_service as link
from app.services import monitoring_team_service as svc
from tests.conftest import login, make_user

URL = "/api/v1/monitoring/team"
NOON = att.to_utc(att.today_local(), "12:00")  # a fixed time of today for the service tests


class FakeMonitoring:
    def __init__(self):
        self.people, self.status, self.calls = [], 200, []

    def __call__(self, request):
        self.calls.append(request)
        if self.status == 0:
            raise httpx.ConnectError("down")
        return httpx.Response(
            self.status, json={"people": self.people} if self.status == 200 else {"detail": "x"}
        )


@pytest.fixture
def mon(monkeypatch):
    fake = FakeMonitoring()
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "http://mon-api:8000")
    monkeypatch.setattr(settings, "MONITORING_API_KEY", "mon-key")
    monkeypatch.setattr(
        link,
        "_client",
        httpx.AsyncClient(transport=httpx.MockTransport(fake), base_url="http://mon-api:8000"),
    )
    yield fake


async def _person(email, **fields) -> User:
    await make_user(email, permissions=fields.pop("permissions", ["leads.view"]))
    async with AsyncSessionLocal() as db:
        u = await db.scalar(select(User).where(User.email == email))
        for k, v in fields.items():
            setattr(u, k, v)
        await db.commit()
        await db.refresh(u)
        return u


async def _admin() -> User:
    """Kept only for an assert that calls it inline (asserts stay word-for-word)."""
    return await make_user("admin@kjsindia.com", role="admin")


async def _team(user: User, day=None, now=NOON) -> dict:
    async with AsyncSessionLocal() as db:
        out = await svc.team(db, await db.merge(user), day or att.today_local(), now)
    return {**out, "by": {p["name"]: p for p in out["people"]}}


async def _in(u: User, hours_ago=2.0, out_ago=None):
    async with AsyncSessionLocal() as db:
        await att.check_in(db, await db.merge(u), now=NOON - timedelta(hours=hours_ago))
        if out_ago is not None:
            await att.check_out(db, await db.merge(u), now=NOON - timedelta(hours=out_ago))


def _laptop(u: User, status="WORKING", using=None, **day):
    return {
        "employee_id": str(u.id),
        "status": status,
        "online": True,
        "using": using,
        "devices": [{"hostname": "LAP-1", "last_seen_at": NOON.isoformat()}],
        "day": {"worked_min": 100, "active_min": 80, "idle_min": 20, "productive_pct": 75.0, **day},
    }


async def test_an_admin_sees_everyone_active_from_a_to_z(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    await _person("zed@kjsindia.com")
    await _person("amy@kjsindia.com")
    await _person("gone@kjsindia.com", status="disabled")
    out = await _team(admin)
    names = [p["name"] for p in out["people"]]
    assert [n for n in names if n in ("amy", "zed", "gone")] == ["amy", "zed"] and names == sorted(names)
    assert out["link"] == "ok" and out["today"] and out["page_size"] == 50


async def test_a_manager_sees_only_their_team_and_only_what_they_may(mon):
    boss = await _person("boss@kjsindia.com", permissions=["leads.view", "monitoring.view"])
    mine = await _person("mine@kjsindia.com", reporting_to=boss.id)
    other = await _person("other@kjsindia.com")
    mon.people = [_laptop(mine), _laptop(other)]
    out = await _team(boss)
    assert [p["name"] for p in out["people"]] == ["mine"]
    p = out["by"]["mine"]
    assert (
        p["attendance"] is None
        and p["work"] is None
        and p["laptop"]["hostname"] == "LAP-1"
        and p["now"] == "WORKING"
    )
    assert out["sees"] == {"attendance": False, "work": False}


async def test_a_manager_with_the_permissions_sees_those_parts(mon):
    boss = await _person(
        "boss@kjsindia.com", permissions=["leads.view_all", "attendance.manage", "monitoring.view"]
    )
    await _person("mine@kjsindia.com", reporting_to=boss.id)
    p = (await _team(boss))["by"]["mine"]
    assert p["attendance"]["state"] and p["work"] == svc.NO_WORK


async def test_attendance_breaks_and_the_state_now(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    working, paused, left, away = [
        await _person(f"{n}@kjsindia.com") for n in ("working", "paused", "left", "away")
    ]
    await _in(working)
    await _in(paused, 3)
    await _in(left, 3, out_ago=1)
    async with AsyncSessionLocal() as db:
        await break_service.start(db, await db.merge(paused), now=NOON - timedelta(minutes=30))
    by = (await _team(admin))["by"]
    assert by["working"]["now"] == "IN" and by["working"]["attendance"]["check_in"] == "10:00"
    assert by["working"]["attendance"]["worked_min"] == 120
    assert by["paused"]["now"] == "BREAK" and by["paused"]["attendance"]["break_min"] == 30
    assert by["left"]["now"] == "OUT" and by["left"]["attendance"]["check_out"] == "11:00"
    assert by["away"]["now"] == "OUT" and by["away"]["attendance"]["check_in"] is None


async def test_the_laptop_says_more_than_attendance(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    a, b, c = [await _person(f"{n}@kjsindia.com") for n in ("a", "b", "c")]
    for u in (a, b, c):
        await _in(u)
    mon.people = [_laptop(a, "LOCKED"), _laptop(b, "WORKING", using="example.com"), _laptop(c, "OFF_DUTY")]
    by = (await _team(admin))["by"]
    assert by["a"]["now"] == "LOCKED"
    assert (
        by["b"]["now"] == "WORKING"
        and by["b"]["laptop"]["using"] == "example.com"
        and by["b"]["laptop"]["day"]["active_min"] == 80
    )
    assert by["c"]["now"] == "IN"  # checked in here, the laptop has not heard yet


async def test_work_counts_are_this_persons_and_this_days(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    me, other = await _person("me@kjsindia.com"), await _person("other@kjsindia.com")
    async with AsyncSessionLocal() as db:
        lead = Lead(
            source="enquiry_form",
            name="Buyer",
            consent=True,
            consent_at=NOON,
            status="contacted",
            assigned_to=me.id,
        )
        db.add(lead)
        await db.flush()
        for kind, at, uid in (
            ("call", NOON, me.id),
            ("call", NOON, me.id),
            ("email", NOON, me.id),
            ("note", NOON, me.id),
            ("handover", NOON, me.id),
            ("call", NOON - timedelta(days=1), me.id),
            ("call", NOON, other.id),
        ):
            db.add(LeadNote(lead_id=lead.id, user_id=uid, kind=kind, text="x", created_at=at))
        db.add(Task(title="t", assignee_id=me.id, status="done", completed_at=NOON))
        db.add(Task(title="t", assignee_id=me.id, status="done", completed_at=NOON - timedelta(days=2)))
        db.add(Task(title="t", assignee_id=me.id, status="todo"))
        await db.commit()
    w = (await _team(admin))["by"]["me"]["work"]
    assert (w["calls"], w["emails"], w["notes"], w["tasks_done"], w["open_leads"]) == (2, 1, 2, 1, 1)


async def test_open_leads_are_the_not_closed_ones_today_only(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        for status, age in (("new", 20), ("new", 0), ("closed", 20)):
            db.add(
                Lead(
                    source="enquiry_form",
                    name="B",
                    consent=True,
                    consent_at=now,
                    status=status,
                    assigned_to=me.id,
                    created_at=now - timedelta(days=age),
                )
            )
        await db.commit()
    w = (await _team(admin, now=now))["by"]["me"]["work"]
    assert w["open_leads"] == 2 and "late_leads" not in w  # leads have no timers: no "late" count
    past = await _team(admin, day=att.local_day(now) - timedelta(days=1), now=now)
    assert (
        past["by"]["me"]["work"]["open_leads"] == 0 and past["by"]["me"]["now"] is None and not past["today"]
    )


@pytest.mark.parametrize("status, link_", [(0, "down"), (500, "down"), (404, "down")])
async def test_without_the_monitoring_server_our_own_data_still_shows(mon, status, link_):
    admin = await make_user("admin@kjsindia.com", role="admin")
    u = await _person("me@kjsindia.com")
    await _in(u)
    mon.status = status
    out = await _team(admin)
    assert out["link"] == link_ and out["by"]["me"]["laptop"] is None and out["by"]["me"]["now"] == "IN"


async def test_not_set_up_is_said(mon, monkeypatch):
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "")
    assert (await _team(await _admin()))["link"] == "not_set_up"


async def test_someone_without_a_laptop_has_none(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    u = await _person("me@kjsindia.com")
    mon.people = [
        {
            "employee_id": str(u.id),
            "status": "NO_DEVICE",
            "online": False,
            "devices": [],
            "day": None,
            "using": None,
        }
    ]
    assert (await _team(admin))["by"]["me"]["laptop"] is None


async def test_over_http(client, mon, monkeypatch):
    await make_user("admin@kjsindia.com", role="admin")
    await make_user("e@kjsindia.com")
    assert (await client.get(URL)).status_code == 401
    await login(client, "e@kjsindia.com")
    assert (await client.get(URL)).status_code == 403
    await login(client, "admin@kjsindia.com")
    r = await client.get(URL)
    assert r.status_code == 200 and r.json()["day"] == att.today_local().isoformat()
    tomorrow = (att.today_local() + timedelta(days=1)).isoformat()
    assert (await client.get(URL, params={"date": tomorrow})).status_code == 422
    assert (await client.get(URL, params={"date": "nonsense"})).status_code == 422
    monkeypatch.setenv("KJS__MODULES__MONITORING", "off")
    ini.reload_now()
    assert (await client.get(URL)).status_code == 404


async def test_no_database_connection_is_held_while_monitoring_answers(mon, monkeypatch):
    admin = await make_user("admin@kjsindia.com", role="admin")
    held = []
    async with AsyncSessionLocal() as db:

        async def spy(*a, **k):
            held.append(db.in_transaction())
            return {"people": []}

        monkeypatch.setattr(svc.svc, "call", spy)
        await svc.team(db, await db.get(User, admin.id), att.today_local(), NOON)
    assert held == [False]


async def test_worked_time_of_someone_back_after_a_check_out(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    u = await _person("me@kjsindia.com")
    await _in(u, 4, out_ago=3)  # one hour
    await _in(u, 0.5)  # and half an hour so far
    a = (await _team(admin))["by"]["me"]["attendance"]
    assert a["worked_min"] == 90 and a["in_now"]


# ---------- Review of #167 ----------
async def test_a_night_shift_is_still_in_after_midnight(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    u, old = await _person("night@kjsindia.com"), await _person("forgot@kjsindia.com")
    midnight = att.to_utc(att.today_local(), "00:00")
    async with AsyncSessionLocal() as db:
        await att.check_in(db, await db.merge(u), now=midnight - timedelta(hours=2))
        await att.check_in(
            db, await db.merge(old), now=midnight - timedelta(hours=23)
        )  # forgotten, not a night shift
    by = (await _team(admin, now=midnight + timedelta(minutes=30)))["by"]
    assert by["night"]["now"] == "IN" and by["night"]["attendance"]["worked_min"] == 150
    assert by["forgot"]["now"] == "OUT"


@pytest.mark.parametrize(
    "body",
    [b"<html>maintenance</html>", b'{"people": null}', b'{"people": ["x"]}', b"[]", b'{"people": [{}]}'],
)
async def test_an_answer_that_is_not_ours_never_breaks_the_page(mon, monkeypatch, body):
    admin = await make_user("admin@kjsindia.com", role="admin")
    u = await _person("me@kjsindia.com")
    await _in(u)
    monkeypatch.setattr(
        link,
        "_client",
        httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)),
            base_url="http://mon-api:8000",
        ),
    )
    out = await _team(admin)
    assert out["link"] == "down" and out["by"]["me"]["now"] == "IN"


async def test_our_check_out_and_break_beat_an_older_laptop_state(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    left, paused = await _person("left@kjsindia.com"), await _person("paused@kjsindia.com")
    await _in(left, 3, out_ago=1)
    await _in(paused, 3)
    async with AsyncSessionLocal() as db:
        await break_service.start(db, await db.merge(paused), now=NOON - timedelta(minutes=5))
    mon.people = [_laptop(left, "WORKING"), _laptop(paused, "WORKING")]
    by = (await _team(admin))["by"]
    assert (by["left"]["now"], by["paused"]["now"]) == ("OUT", "BREAK")


async def test_an_offline_laptop_says_nothing_but_a_lock(mon):
    admin = await make_user("admin@kjsindia.com", role="admin")
    a, b = await _person("a@kjsindia.com"), await _person("b@kjsindia.com")
    for u in (a, b):
        await _in(u)
    mon.people = [{**_laptop(a, "WORKING"), "online": False}, {**_laptop(b, "LOCKED"), "online": False}]
    by = (await _team(admin))["by"]
    assert (by["a"]["now"], by["b"]["now"]) == ("IN", "LOCKED")
