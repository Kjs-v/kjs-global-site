"""Employee Monitoring, One employee: the day, the timeline, and screenshots (admins only)."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.chat import ChatChannel, ChatMessage
from app.models.lead import Lead, LeadNote
from app.models.task import Task
from app.models.user import User
from app.services import attendance_service as att
from app.services import break_service
from app.services import monitoring_link_service as link
from app.services import monitoring_person_service as svc
from tests.conftest import login, make_user
from tests.test_monitoring_team import NOON, _in, _person

SHOT = "3f0c2b1e-0000-4000-8000-000000000001"
OPEN = {
    "kind": "tab",
    "app_name": "chrome.exe",
    "title": "Song",
    "domain": "youtube.com",
    "url": None,
    "system": False,
    "sound_sec": 60,
    "started_at": NOON.isoformat(),
    "ended_at": (NOON + timedelta(minutes=5)).isoformat(),
}


def _span(a, b, app="excel.exe", source="app", domain=None, idle=False, category="productive"):
    return {
        "source": source,
        "started_at": (NOON - timedelta(minutes=a)).isoformat(),
        "ended_at": (NOON - timedelta(minutes=b)).isoformat(),
        "app_name": app,
        "domain": domain,
        "is_idle": idle,
        "category": category,
    }


class FakeMonitoring:
    def __init__(self):
        self.calls, self.status, self.spans, self.image, self.detail = [], 200, [], b"RIFFwebp", "no"
        self.opened = {
            "employee_id": "1",
            "date": "2026-12-01",
            "kept_days": 90,
            "cut": False,
            "items": [OPEN],
        }

    def __call__(self, r):
        if r.url.path.endswith("/push"):  # a new person being sent over: not what these tests look at
            return httpx.Response(200, json={})
        self.calls.append(r)
        if self.status == 0:
            raise httpx.ConnectError("down")
        if self.status != 200:
            return httpx.Response(self.status, json={"detail": self.detail})
        if r.url.path.endswith("/person-day"):
            return httpx.Response(
                200,
                json={
                    "employee_id": r.url.params["employee_id"],
                    "live": {"status": "WORKING", "online": True, "devices": [{"hostname": "L"}]},
                    "day": {"active_min": 80},
                    "spans": self.spans,
                    "locks": [],
                    "alerts": [],
                    "kept": {"activity_days": 365, "screenshots_days": 30},
                },
            )
        if r.url.path.endswith("/open-items"):
            return httpx.Response(200, json=self.opened)
        if r.url.path.endswith("/screenshots"):
            return httpx.Response(
                200, json={"screenshots": [{"id": SHOT, "taken_at": NOON.isoformat(), "monitor_count": 1}]}
            )
        return httpx.Response(200, content=self.image, headers={"content-type": "image/webp"})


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


async def _day(user, target, day=None):
    async with AsyncSessionLocal() as db:
        return await svc.person(db, await db.merge(user), target.id, day or att.today_local(), NOON)


async def test_an_admin_sees_the_whole_day(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    await _in(me)
    mon.spans = [_span(60, 40), _span(40, 20, idle=True)]
    d = await _day(admin, me)
    assert (
        d["now"] == "WORKING"
        and d["attendance"]["worked_min"] == 120
        and d["laptop"]["day"]["active_min"] == 80
    )
    assert [b["kind"] for b in d["bar"]] == ["productive", "idle"] and len(d["week"]["days"]) == 7
    assert d["sees"] == {"attendance": True, "work": True, "screenshots": True, "tasks": True}


async def test_the_timeline_joins_everything_newest_first(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    await _in(me, 3)
    async with AsyncSessionLocal() as db:
        u = await db.merge(me)
        await break_service.start(db, u, now=NOON - timedelta(minutes=100))
        await break_service.end(db, u, now=NOON - timedelta(minutes=90))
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
        db.add(
            LeadNote(
                lead_id=lead.id,
                user_id=me.id,
                kind="call",
                text="asked for a quote",
                created_at=NOON - timedelta(minutes=50),
            )
        )
        db.add(
            Task(
                title="Send sheet",
                assignee_id=me.id,
                status="done",
                completed_at=NOON - timedelta(minutes=30),
            )
        )
        await db.commit()
    mon.spans = [_span(80, 70), _span(69, 60)]
    d = await _day(admin, me)
    assert [i["text"] for i in d["timeline"]] == [
        "Task finished: Send sheet",
        "Call logged on Buyer: asked for a quote",
        "excel.exe",
        "Back from break",
        "Break started",
        "Checked in",
    ]
    assert d["timeline"][2]["minutes"] == 20  # the two spans are one line
    assert (d["timeline"][2]["seconds"], d["timeline"][2]["source"]) == (
        19 * 60,
        "app",
    )  # without the gap between them
    assert d["lists"]["leads"][0]["name"] == "Buyer" and d["lists"]["tasks"][0]["title"] == "Send sheet"
    assert len(d["breaks"]) == 1


async def test_the_timeline_page_size_comes_from_the_config(mon, monkeypatch):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    assert (await _day(admin, me))["timeline_page_size"] == 10
    monkeypatch.setenv("KJS__MONITORING_LINK__TIMELINE_PAGE_SIZE", "25")
    ini.reload_now()
    assert (await _day(admin, me))["timeline_page_size"] == 25


async def test_sites_and_apps_are_separate_lines(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    mon.spans = [
        _span(60, 40, "chrome.exe"),
        _span(60, 50, source="web", domain="a.com"),
        _span(50, 40, source="web", domain="b.com"),
        _span(40, 30, "chrome.exe"),
    ]
    texts = [i["text"] for i in (await _day(admin, me))["timeline"]]
    assert sorted(texts) == ["a.com", "b.com", "chrome.exe"]


async def test_chats_are_never_shown(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    async with AsyncSessionLocal() as db:
        ch = ChatChannel(kind="channel", name="general", created_by=me.id)
        db.add(ch)
        await db.flush()
        db.add(ChatMessage(channel_id=ch.id, sender_id=me.id, body="private words"))
        await db.commit()
    assert "private words" not in str(await _day(admin, me))


async def test_a_manager_sees_only_their_people_and_only_allowed_parts(mon):
    boss = await _person("boss@kjsindia.com", permissions=["leads.view", "monitoring.view"])
    mine, other = (
        await _person("mine@kjsindia.com", reporting_to=boss.id),
        await _person("other@kjsindia.com"),
    )
    await _in(mine)
    d = await _day(boss, mine)
    assert (
        d["attendance"] is None
        and d["work"] is None
        and d["week"] is None
        and d["lists"] is None
        and d["breaks"] == []
    )
    assert [i for i in d["timeline"] if i["from"] != "laptop"] == [] and not d["sees"]["screenshots"]
    for who in (other, boss):  # not theirs, not even themselves here
        with pytest.raises(svc.AppError) as e:
            await _day(boss, who)
        assert e.value.status_code == 404


@pytest.mark.parametrize(
    "status, known, expect", [(0, True, "down"), (500, True, "down"), (404, True, "down"), (404, False, "ok")]
)
async def test_without_the_monitoring_server_our_part_still_shows(mon, status, known, expect):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    await _in(me)
    mon.status = status
    if not known:  # its own words; any other 404 (an old version, a proxy) is not "no laptop"
        mon.detail = f"employee {me.id} not found"
    d = await _day(admin, me)
    assert (
        d["link"] == expect
        and d["laptop"] is None
        and d["now"] == "IN"
        and d["timeline"][-1]["text"] == "Checked in"
    )


@pytest.mark.parametrize(
    "body",
    [
        b"<html>",
        b"[]",
        b"{}",
        b'{"spans": [{"x": 1}]}',
        b'{"spans": null}',
        b'{"spans": []}',
        b'{"spans": [], "locks": [], "alerts": [], "day": null, "kept": {"screenshots_days": 30}, "live": "x"}',
        b'{"spans": [], "locks": {}, "alerts": [], "day": null, "kept": {"screenshots_days": 30}, "live": null}',
    ],
)
async def test_an_answer_that_is_not_ours_never_breaks_the_page(mon, monkeypatch, body):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    monkeypatch.setattr(
        link,
        "_client",
        httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)),
            base_url="http://mon-api:8000",
        ),
    )
    d = await _day(admin, me)
    assert d["link"] == "down" and d["laptop"] is None and d["bar"] == []


async def test_tasks_need_their_own_permission(mon):
    boss = await _person("boss@kjsindia.com", permissions=["leads.view", "leads.view_all", "monitoring.view"])
    mine = await _person("mine@kjsindia.com", reporting_to=boss.id)
    async with AsyncSessionLocal() as db:
        db.add_all(
            [
                Task(title="private to-do", assignee_id=mine.id),
                Task(
                    title="private done",
                    assignee_id=mine.id,
                    status="done",
                    completed_at=NOON - timedelta(minutes=5),
                ),
            ]
        )
        await db.commit()
    d = await _day(boss, mine)
    assert "private" not in str(d) and d["sees"]["work"] and not d["sees"]["tasks"]
    async with AsyncSessionLocal() as db:
        (await db.get(User, boss.id)).permissions = ["leads.view", "monitoring.view", "tasks.assign"]
        await db.commit()
        boss = await db.get(User, boss.id)
    d = await _day(boss, mine)
    assert [t["title"] for t in d["lists"]["tasks"]] == ["private done", "private to-do"] and d["lists"][
        "leads"
    ] == []


async def test_a_long_list_keeps_the_longest_untouched_lead_and_says_it_was_cut(mon, monkeypatch):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    monkeypatch.setenv("KJS__MONITORING_LINK__PERSON_LIST_SIZE", "10")
    ini.reload_now()
    old = NOON - timedelta(days=90)
    async with AsyncSessionLocal() as db:
        for i in range(11):
            db.add(
                Lead(
                    source="internal",
                    name=f"new {i}",
                    consent=True,
                    consent_at=NOON,
                    status="contacted",
                    assigned_to=me.id,
                    responded_at=NOON,
                    created_at=NOON,
                    updated_at=NOON,
                )
            )
        db.add(
            Lead(
                source="internal",
                name="untouched",
                consent=True,
                consent_at=old,
                status="new",
                assigned_to=me.id,
                created_at=old,
                updated_at=old,
            )
        )
        await db.commit()
    lists = (await _day(admin, me))["lists"]
    assert (
        len(lists["leads"]) == 10
        and lists["leads"][0]["name"] == "untouched"  # untouched for 90 days: first
        and "sla" not in lists["leads"][0]
        and lists["more_leads"]
        and not lists["more_tasks"]
    )


async def test_a_night_shifts_break_is_on_the_day_it_happened(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    day = att.today_local()
    start = att.to_utc(day, "02:00")
    async with AsyncSessionLocal() as db:
        u = await db.merge(me)
        await att.check_in(db, u, now=att.to_utc(day - timedelta(days=1), "22:00"))
        await break_service.start(db, u, now=start)
        await break_service.end(db, u, now=start + timedelta(minutes=30))
    d = await _day(admin, me)
    assert [(b["start"], b["end"]) for b in d["breaks"]] == [(start, start + timedelta(minutes=30))]
    assert (await _day(admin, me, day - timedelta(days=1)))["breaks"] == []


async def test_a_break_running_over_midnight_is_on_todays_bar(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    day = att.today_local()
    start, now = att.to_utc(day - timedelta(days=1), "23:50"), att.to_utc(day, "00:20")
    async with AsyncSessionLocal() as db:
        u = await db.merge(me)
        await att.check_in(db, u, now=att.to_utc(day - timedelta(days=1), "22:00"))
        await break_service.start(db, u, now=start)
    async with AsyncSessionLocal() as db:
        d = await svc.person(db, await db.merge(admin), me.id, day, now)
    assert [(b["start"], b["end"]) for b in d["breaks"]] == [(start, now)]


async def test_a_break_forgotten_days_ago_is_not_on_todays_bar(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    day = att.today_local()
    async with AsyncSessionLocal() as db:
        u = await db.merge(me)
        await att.check_in(db, u, now=att.to_utc(day - timedelta(days=3), "10:00"))
        await break_service.start(db, u, now=att.to_utc(day - timedelta(days=3), "11:00"))
    assert (await _day(admin, me))["breaks"] == []


async def test_screenshots_are_for_admins_and_every_look_is_recorded(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    boss = await _person(
        "boss@kjsindia.com", permissions=["leads.view", "monitoring.view", "monitoring.approve"]
    )
    async with AsyncSessionLocal() as db:
        (await db.get(User, me.id)).reporting_to = boss.id
        await db.commit()
    url = f"/api/v1/monitoring/people/{me.id}/screenshots"
    day = att.today_local().isoformat()
    await login(client, "boss@kjsindia.com")
    assert (await client.get(url, params={"date": day})).status_code == 403
    assert (await client.get(f"{url}/{SHOT}/full")).status_code == 403
    await login(client, "admin@kjsindia.com")
    assert [s["id"] for s in (await client.get(url, params={"date": day})).json()["screenshots"]] == [SHOT]
    r = await client.get(f"{url}/{SHOT}/full")
    assert r.status_code == 200 and r.content == b"RIFFwebp" and r.headers["content-type"] == "image/webp"
    assert "no-store" in r.headers["cache-control"] and r.headers["x-content-type-options"] == "nosniff"
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        rows = (
            await db.scalars(
                select(AuditLog).where(AuditLog.action.like("monitoring.screenshot%")).order_by(AuditLog.id)
            )
        ).all()
    assert [(a.action, a.actor_id, a.entity_id) for a in rows] == [
        ("monitoring.screenshots_viewed", admin.id, str(me.id)),
        ("monitoring.screenshot_opened", admin.id, str(me.id)),
    ]
    assert all(c.headers["x-actor"] == str(admin.id) for c in mon.calls)


@pytest.mark.parametrize("path", ["nonsense/full", f"{SHOT}/raw", "..%2f..%2fx/full", f"{SHOT}x/full"])
async def test_a_bad_picture_address_never_reaches_the_monitoring_server(client, mon, path):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    assert (await client.get(f"/api/v1/monitoring/people/{me.id}/screenshots/{path}")).status_code == 404
    assert mon.calls == []


async def test_screenshots_when_the_server_does_not_have_them_yet(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    url, mon.status = f"/api/v1/monitoring/people/{me.id}/screenshots", 404
    assert (await client.get(url)).status_code == 503  # an old version: not "no screenshots"
    mon.detail = f"employee {me.id} not found"
    assert (await client.get(url)).json() == {"screenshots": []}


async def test_an_admin_without_a_linked_account_is_told(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    mon.status = 403
    r = await client.get(
        f"/api/v1/monitoring/people/{me.id}/screenshots", params={"date": att.today_local().isoformat()}
    )
    assert r.status_code == 403 and r.json()["code"] == "not_linked"


async def test_a_manager_can_pick_only_their_people():
    boss = await _person("boss@kjsindia.com", permissions=["leads.view", "monitoring.view"])
    await _person("mine@kjsindia.com", reporting_to=boss.id)
    await _person("gone@kjsindia.com", reporting_to=boss.id, status="disabled")
    async with AsyncSessionLocal() as db:
        out = await svc.people(db, await db.merge(boss))
    assert [p["name"] for p in out["people"]] == ["mine"]


async def test_over_http(client, mon, monkeypatch):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    url = f"/api/v1/monitoring/people/{me.id}"
    assert (await client.get(url)).status_code == 401
    await login(client, "me@kjsindia.com")
    assert (await client.get(url)).status_code == 403
    await login(client, "admin@kjsindia.com")
    assert (await client.get(url)).json()["user"]["name"] == "me"
    assert "me" in [p["name"] for p in (await client.get("/api/v1/monitoring/people")).json()["people"]]
    assert (await client.get("/api/v1/monitoring/people/999999")).status_code == 404
    assert (await client.get("/api/v1/monitoring/people/99999999999")).status_code == 422
    tomorrow = (att.today_local() + timedelta(days=1)).isoformat()
    assert (await client.get(url, params={"date": tomorrow})).status_code == 422
    monkeypatch.setenv("KJS__MODULES__MONITORING", "off")
    ini.reload_now()
    assert (await client.get(url)).status_code == 404


# ---------- Open apps and tabs ----------
async def test_open_items_are_for_admins_and_every_look_is_recorded(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    boss = await _person(
        "boss@kjsindia.com", permissions=["leads.view", "monitoring.view", "monitoring.approve"]
    )
    async with AsyncSessionLocal() as db:
        (await db.get(User, me.id)).reporting_to = boss.id
        await db.commit()
    url, day = f"/api/v1/monitoring/people/{me.id}/open-items", att.today_local().isoformat()
    assert (await client.get(url)).status_code == 401
    for who in ("boss@kjsindia.com", "me@kjsindia.com"):
        await login(client, who)
        assert (await client.get(url, params={"date": day})).status_code == 403
    assert mon.calls == []
    await login(client, "admin@kjsindia.com")
    r = await client.get(url, params={"date": day, "kind": "tab", "q": " You% ", "system": "true"})
    assert (
        r.json() == {"items": [OPEN], "cut": False, "kept_days": 90}
        and "no-store" in r.headers["cache-control"]
    )
    call = mon.calls[-1]
    assert dict(call.url.params) == {
        "employee_id": str(me.id),
        "date": day,
        "kind": "tab",
        "q": "You%",
        "system": "true",
    }
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        rows = (
            await db.scalars(select(AuditLog).where(AuditLog.action == "monitoring.open_items_viewed"))
        ).all()
    assert [(a.actor_id, a.entity_id) for a in rows] == [(admin.id, str(me.id))]
    assert rows[0].after == {"day": day, "kind": "tab", "search": "You%", "system": True}
    assert call.headers["x-actor"] == str(admin.id)


async def test_a_search_with_a_nul_is_answered(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    r = await client.get(f"/api/v1/monitoring/people/{me.id}/open-items?q=a%00b")
    assert r.status_code == 200 and mon.calls[-1].url.params["q"] == "ab"


async def test_two_laptops_at_once_are_not_used_twice(mon):
    admin, me = await make_user("admin@kjsindia.com", role="admin"), await _person("me@kjsindia.com")
    mon.spans = [_span(60, 0), _span(60, 0), _span(50, 30)]
    (one,) = [i for i in (await _day(admin, me))["timeline"] if i["from"] == "laptop"]
    assert (one["seconds"], one["minutes"]) == (3600, 60)


async def test_open_items_without_filters_send_none(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    await client.get(f"/api/v1/monitoring/people/{me.id}/open-items", params={"q": "   "})
    assert set(mon.calls[-1].url.params) == {"employee_id", "date"}


@pytest.mark.parametrize(
    "params",
    [{"kind": "keylog"}, {"q": "x" * 201}, {"system": "maybe"}, {"date": "2026-13-01"}, {"date": "x"}],
)
async def test_odd_open_item_filters_never_reach_the_monitoring_server(client, mon, params):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    assert (
        await client.get(f"/api/v1/monitoring/people/{me.id}/open-items", params=params)
    ).status_code == 422
    assert mon.calls == []


async def test_open_items_when_the_server_cannot_answer(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    url = f"/api/v1/monitoring/people/{me.id}/open-items"
    mon.status = 404
    assert (await client.get(url)).status_code == 503  # an old version: not "nothing was open"
    mon.detail = f"employee {me.id} not found"
    assert (await client.get(url)).json()["items"] == []
    mon.status = 403
    assert (await client.get(url)).json()["code"] == "not_linked"
    for status in (0, 500):
        mon.status = status
        assert (await client.get(url)).status_code == 503


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {},
        {"items": None},
        {"items": ["x"]},
        {"items": [{**OPEN, "started_at": None}]},
        {"items": [{**OPEN, "started_at": "0001-01-01T00:00:00+05:30"}], "cut": False, "kept_days": 90},
        {"items": {}, "cut": False, "kept_days": 90},
        {"items": [{**OPEN, "app_name": 5}], "cut": False, "kept_days": 90},
        {"items": [{**OPEN, "title": {}}], "cut": False, "kept_days": 90},
        {"items": [{**OPEN, "kind": "x"}]},
        {"items": [OPEN], "cut": False, "kept_days": "90"},
    ],
)
async def test_an_odd_answer_is_not_answering_never_a_crash(client, mon, bad):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    mon.opened = bad
    r = await client.get(f"/api/v1/monitoring/people/{me.id}/open-items")
    assert r.status_code == 503 and r.json()["code"] == "monitoring_unreachable"


async def test_open_items_are_off_with_the_module(client, mon, monkeypatch):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    monkeypatch.setenv("KJS__MODULES__MONITORING", "off")
    ini.reload_now()
    assert (await client.get(f"/api/v1/monitoring/people/{me.id}/open-items")).status_code == 404
    assert mon.calls == []


async def test_times_are_written_so_that_every_browser_reads_them(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    me = await _person("me@kjsindia.com")
    await login(client, "admin@kjsindia.com")
    mon.opened = {
        "items": [{**OPEN, "started_at": "2026-W49-2T05:00:00+00:00", "ended_at": "20261201T060000+0000"}],
        "cut": False,
        "kept_days": 90,
    }
    (i,) = (await client.get(f"/api/v1/monitoring/people/{me.id}/open-items")).json()["items"]
    assert (i["started_at"], i["ended_at"]) == ("2026-12-01T05:00:00+00:00", "2026-12-01T06:00:00+00:00")
