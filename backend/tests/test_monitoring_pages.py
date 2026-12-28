"""Laptop monitoring pages (Phase 3): who sees whom, unlock decisions, the bell from monitoring pushes, the
catch-up job and the live stream. The monitoring server is faked (httpx.MockTransport): no real calls."""

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.monitoring_link import MonitoringLinkState
from app.models.notification import Notification
from app.models.user import User
from app.services import monitoring_link_service as link
from app.services import monitoring_service as svc
from tests.conftest import HDR, login, make_user, signed_in

FEED_KEY = "k" * 40
PUSH = "/api/v1/integrations/monitoring/api/monitoring/push"


class FakeMonitoring:
    """Answers like monitering/backend/app/api/crm.py."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.employees: list[dict] = []
        self.requests: list[dict] = []
        self.alerts: list[dict] = []
        self.down = False
        self.decision_status = 200

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("monitoring down")
        assert request.headers["x-api-key"] == "mon-key"
        self.calls.append(request)
        path = request.url.path
        if path == "/api/crm/live-status":
            return httpx.Response(200, json={"employees": self.employees})
        if path == "/api/crm/alerts":
            return httpx.Response(200, json={"alerts": self.alerts})
        if path == "/api/crm/unlock-requests":
            return httpx.Response(200, json={"requests": self.requests})
        if path.startswith("/api/crm/unlock-requests/") and path.endswith("/decision"):
            if self.decision_status != 200:
                return httpx.Response(
                    self.decision_status, json={"detail": "not allowed to decide for this employee"}
                )
            return httpx.Response(
                200, json={"id": int(path.split("/")[4]), "decision": json.loads(request.content)["decision"]}
            )
        if path == "/api/crm/reports/daily":
            return httpx.Response(
                200, json={"employee_id": request.url.params["employee_id"], "worked_min": 300}
            )
        return httpx.Response(404, json={"detail": "no such path"})


@pytest.fixture
def mon(monkeypatch):
    fake = FakeMonitoring()
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "http://mon-api:8000")
    monkeypatch.setattr(settings, "MONITORING_API_KEY", "mon-key")
    monkeypatch.setattr(settings, "MONITORING_FEED_KEY", FEED_KEY)
    monkeypatch.setattr(
        link,
        "_client",
        httpx.AsyncClient(
            transport=httpx.MockTransport(fake),
            base_url="http://mon-api:8000",
            headers={"X-Api-Key": "mon-key"},
        ),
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


async def _team():
    """A manager (view + approve) with one report, and someone from another team."""
    boss = await _person(
        "boss@kjsindia.com", permissions=["leads.view", "monitoring.view", "monitoring.approve"]
    )
    mine = await _person("mine@kjsindia.com", reporting_to=boss.id)
    other = await _person("other@kjsindia.com")
    return boss, mine, other


def _row(u: User, **extra) -> dict:
    return {"employee_id": str(u.id), "name": u.name, **extra}


# ---------- Who sees whom ----------
async def test_a_manager_sees_only_their_team(client, mon):
    boss, mine, other = await _team()
    mon.employees = [_row(mine, status="WORKING"), _row(other, status="OFF_DUTY")]
    await login(client, "boss@kjsindia.com")
    r = await client.get("/api/v1/monitoring/live")
    assert r.status_code == 200 and [e["employee_id"] for e in r.json()["employees"]] == [str(mine.id)]


async def test_an_admin_sees_everyone(client, mon):
    _, mine, other = await _team()
    mon.employees = [_row(mine), _row(other)]
    await signed_in(client, "admin@kjsindia.com", role="admin")
    r = await client.get("/api/v1/monitoring/live")
    assert len(r.json()["employees"]) == 2


async def test_staff_without_the_permission_are_refused(client, mon):
    await _team()
    await login(client, "mine@kjsindia.com")
    for path in (
        "/api/v1/monitoring/live",
        "/api/v1/monitoring/alerts",
        "/api/v1/monitoring/unlock-requests",
    ):
        assert (await client.get(path)).status_code == 403, path
    r = await client.post(
        "/api/v1/monitoring/unlock-requests/1/decision", headers=HDR, json={"decision": "approved"}
    )
    assert r.status_code == 403
    # refused before the monitoring server was asked anything (background employee pushes from creating the users
    # are not page calls)
    assert [c.url.path for c in mon.calls if not c.url.path.endswith("/push")] == []


async def test_area_off_is_404(client, mon, monkeypatch):
    await _team()
    monkeypatch.setenv("KJS__MODULES__MONITORING", "off")
    ini.reload_now()
    await login(client, "boss@kjsindia.com")
    r = await client.get("/api/v1/monitoring/live")
    assert r.status_code == 404 and r.json()["code"] == "module_off"


async def test_not_logged_in_is_401(client, mon):
    assert (await client.get("/api/v1/monitoring/live")).status_code == 401


# ---------- Unlock decisions ----------
async def test_a_manager_approves_their_report_and_it_is_audited(client, mon):
    boss, mine, _ = await _team()
    mon.requests = [{"id": 7, **_row(mine), "decision": None}]
    await login(client, "boss@kjsindia.com")
    waiting = (await client.get("/api/v1/monitoring/unlock-requests")).json()["requests"]
    assert [w["id"] for w in waiting] == [7]
    assert mon.calls[-1].url.params["manager_id"] == str(boss.id)
    r = await client.post(
        "/api/v1/monitoring/unlock-requests/7/decision",
        headers=HDR,
        json={"decision": "approved", "comment": "in a meeting", "actor": "999"},
    )
    assert r.status_code == 200, r.text
    decision_call = mon.calls[-1]
    assert decision_call.headers["x-actor"] == str(boss.id)  # the logged-in person, never the body
    assert json.loads(decision_call.content) == {"decision": "approved", "comment": "in a meeting"}
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(AuditLog).where(AuditLog.action == "monitoring.unlock_approved"))
    assert row is not None


async def test_a_manager_cannot_decide_for_another_team(client, mon):
    _, _, other = await _team()
    mon.requests = [{"id": 8, **_row(other), "decision": None}]
    await login(client, "boss@kjsindia.com")
    r = await client.post(
        "/api/v1/monitoring/unlock-requests/8/decision", headers=HDR, json={"decision": "approved"}
    )
    assert r.status_code == 403 and r.json()["code"] == "not_your_team"
    assert not any(c.url.path.endswith("/decision") for c in mon.calls)


async def test_only_an_admin_decides_about_an_admins_lock(client, mon):
    _, mine, _ = await _team()
    mon.requests = [
        {"id": 7, **_row(mine), "decision": None, "kind": "admin"},
        {"id": 8, **_row(mine), "decision": None, "kind": "idle"},
    ]
    url = "/api/v1/monitoring/unlock-requests"
    await login(client, "boss@kjsindia.com")
    rows = (await client.get(url)).json()["requests"]
    assert [(r["id"], r["may_decide"]) for r in rows] == [(7, False), (8, True)]
    r = await client.post(f"{url}/7/decision", headers=HDR, json={"decision": "approved"})
    assert (r.status_code, r.json()["code"]) == (403, "admin_only")
    assert not any(c.url.path.endswith("/decision") for c in mon.calls)
    await signed_in(client, "admin@kjsindia.com", role="admin")
    assert all(r["may_decide"] for r in (await client.get(url)).json()["requests"])
    r = await client.post(f"{url}/7/decision", headers=HDR, json={"decision": "approved"})
    assert r.status_code == 200


async def test_the_monitoring_servers_refusal_is_explained(client, mon):
    await make_user("admin@kjsindia.com", role="admin")
    mon.decision_status = 403  # an admin without a linked monitoring account
    await login(client, "admin@kjsindia.com")
    r = await client.post(
        "/api/v1/monitoring/unlock-requests/9/decision", headers=HDR, json={"decision": "rejected"}
    )
    assert r.status_code == 403 and r.json()["code"] == "not_your_approval"


async def test_a_bad_decision_value_is_422(client, mon):
    await _team()
    await login(client, "boss@kjsindia.com")
    r = await client.post(
        "/api/v1/monitoring/unlock-requests/1/decision", headers=HDR, json={"decision": "maybe"}
    )
    assert r.status_code == 422


# ---------- Day reports ----------
async def test_everyone_sees_their_own_day_but_not_others(client, mon):
    _, mine, other = await _team()
    await login(client, "mine@kjsindia.com")
    r = await client.get("/api/v1/monitoring/me/today")
    assert r.status_code == 200 and r.json()["employee_id"] == str(mine.id)
    r = await client.get(
        "/api/v1/monitoring/reports/daily", params={"employee_id": str(other.id), "date": "2026-11-27"}
    )
    assert r.status_code == 403


async def test_a_manager_sees_a_reports_day_but_not_another_teams(client, mon):
    _, mine, other = await _team()
    await login(client, "boss@kjsindia.com")
    ok = await client.get(
        "/api/v1/monitoring/reports/daily", params={"employee_id": str(mine.id), "date": "2026-11-27"}
    )
    no = await client.get(
        "/api/v1/monitoring/reports/daily", params={"employee_id": str(other.id), "date": "2026-11-27"}
    )
    assert ok.status_code == 200 and no.status_code == 403


# ---------- When the monitoring server is away ----------
async def test_monitoring_down_is_a_clear_503(client, mon):
    await _team()
    mon.down = True
    await login(client, "boss@kjsindia.com")
    r = await client.get("/api/v1/monitoring/live")
    assert r.status_code == 503 and r.json()["code"] == "monitoring_unreachable"


async def test_not_set_up_is_a_clear_503(client, mon, monkeypatch):
    await _team()
    monkeypatch.setattr(settings, "MONITORING_BASE_URL", "")
    await login(client, "boss@kjsindia.com")
    r = await client.get("/api/v1/monitoring/live")
    assert r.status_code == 503 and r.json()["code"] == "monitoring_not_set_up"


# ---------- Pushes from the monitoring server: the bell ----------
def _alert(id_: int, kind: str, u: User | None) -> dict:
    return {
        "id": id_,
        "type": kind,
        "created_at": "2026-11-28T09:00:00+00:00",
        "employee_id": str(u.id) if u else None,
        "name": u.name if u else None,
        "data": {},
    }


async def _bells(user_id: int) -> list[Notification]:
    async with AsyncSessionLocal() as db:
        return list((await db.scalars(select(Notification).where(Notification.user_id == user_id))).all())


async def test_a_lock_request_rings_the_managers_bell_once(client, mon):
    boss, mine, _ = await _team()
    body = {"alerts": [_alert(1, "lock.requested", mine)], "devices": [], "unlock_requests": []}
    for _ in range(2):  # sent twice (a retry, or push + catch-up)
        r = await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json=body)
        assert r.status_code == 200, r.text
    bells = await _bells(boss.id)
    assert len(bells) == 1 and bells[0].kind == "monitoring.lock.requested"
    assert (
        bells[0].link == f"/admin/monitoring?employee={mine.id}&alert=1"
        and "Employee Monitoring" in bells[0].body
    )
    assert mine.name in bells[0].title


async def test_a_request_about_an_admins_lock_rings_the_admins_only(client, mon):
    boss, mine, _ = await _team()
    admin = await make_user("admin@kjsindia.com", role="admin")
    alert = {**_alert(1, "lock.requested", mine), "data": {"kind": "admin"}}
    r = await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json={"alerts": [alert]})
    assert r.status_code == 200, r.text
    assert len(await _bells(admin.id)) == 1 and await _bells(boss.id) == []


async def test_with_no_manager_who_can_act_the_admins_hear_it(client, mon):
    await _team()
    loner = await _person("loner@kjsindia.com")  # reports to nobody
    await make_user("admin@kjsindia.com", role="admin")
    await client.post(
        PUSH, headers={"x-api-key": FEED_KEY}, json={"alerts": [_alert(2, "lock.requested", loner)]}
    )
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        boss = await db.scalar(select(User).where(User.email == "boss@kjsindia.com"))
    assert len(await _bells(admin.id)) == 1
    assert await _bells(boss.id) == []  # not boss's team: boss can neither see nor decide it


@pytest.mark.parametrize("kind", ["lock.requested", "lock.escalated", "agent.tampered", "extension.silent"])
async def test_alerts_reach_the_persons_manager_and_the_admins_only(client, mon, kind):
    boss, mine, _ = await _team()
    rival = await _person("rival@kjsindia.com", permissions=["monitoring.view", "monitoring.approve"])
    await make_user("admin@kjsindia.com", role="admin")
    await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json={"alerts": [_alert(30, kind, mine)]})
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
    assert len(await _bells(boss.id)) == 1 and len(await _bells(admin.id)) == 1
    assert await _bells(rival.id) == []


async def test_noisy_alerts_ring_no_bell(client, mon):
    boss, mine, _ = await _team()
    await client.post(
        PUSH,
        headers={"x-api-key": FEED_KEY},
        json={
            "alerts": [
                _alert(3, "agent.offline", mine),
                _alert(4, "crm.sync_failed", None),
                _alert(5, "browser.other", mine),
            ]
        },
    )
    assert await _bells(boss.id) == []


@pytest.mark.parametrize(
    "kind, decide",
    [
        ("lock.requested", True),
        ("lock.escalated", True),
        ("extension.silent", False),
        ("agent.tampered", False),
    ],
)
async def test_only_a_request_asks_for_a_decision(client, mon, kind, decide):
    boss, mine, _ = await _team()
    await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json={"alerts": [_alert(31, kind, mine)]})
    (bell,) = await _bells(boss.id)
    assert ("decide" in bell.body) is decide


async def test_the_push_needs_the_key_and_a_sane_body(client, mon):
    assert (await client.post(PUSH, json={"alerts": []})).status_code == 401
    assert (await client.post(PUSH, headers={"x-api-key": "wrong"}, json={})).status_code == 401
    r = await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json={"alerts": [{}] * 501})
    assert r.status_code == 422
    r = await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json={"alerts": "x"})
    assert r.status_code == 422


async def test_the_catch_up_job_rings_what_a_lost_push_missed_once(mon):
    boss, mine, _ = await _team()
    mon.alerts = [_alert(5, "lock.requested", mine)]
    async with AsyncSessionLocal() as db:
        assert (await svc.alerts_catchup(db))["rung"] == 1
    async with AsyncSessionLocal() as db:
        assert (await svc.alerts_catchup(db))["rung"] == 0
    assert len(await _bells(boss.id)) == 1


async def test_the_catch_up_job_waits_quietly_when_monitoring_is_down(mon):
    mon.down = True
    async with AsyncSessionLocal() as db:
        assert (await svc.alerts_catchup(db)) == {"skipped": "monitoring unreachable"}


# ---------- The live stream ----------
async def test_a_push_reaches_open_tabs_at_once(client, mon):
    boss, mine, _ = await _team()
    q: asyncio.Queue = asyncio.Queue()
    svc._listeners.add(q)
    try:
        await client.post(
            PUSH,
            headers={"x-api-key": FEED_KEY},
            json={
                "alerts": [_alert(6, "lock.requested", mine)],
                "devices": [{"employee_id": str(mine.id), "state": "LOCKED"}],
                "unlock_requests": [{"id": 1, "employee_id": str(mine.id), "decision": None}],
            },
        )
        got = set()
        while not q.empty():
            got.add(q.get_nowait())
        assert got == {"alerts", "live", "unlock", "bell"}
    finally:
        svc._listeners.discard(q)


async def test_the_stream_says_hello_then_passes_changes_on():
    class Req:
        async def is_disconnected(self):
            return False

    gen = svc.stream(Req())
    hello = await gen.__anext__()
    assert hello.startswith("event: hello") and '"refresh_seconds": 60' in hello
    nxt = asyncio.ensure_future(gen.__anext__())
    await asyncio.sleep(0)
    svc.publish("unlock")
    assert (await asyncio.wait_for(nxt, 2)) == 'event: changed\ndata: {"what": "unlock"}\n\n'
    await gen.aclose()
    assert svc.listeners() == 0  # a closed tab leaves nothing behind


async def test_the_stream_needs_a_login_and_the_permission(client, mon):
    await _team()
    assert (await client.get("/api/v1/monitoring/stream")).status_code == 401
    await login(client, "mine@kjsindia.com")
    assert (await client.get("/api/v1/monitoring/stream")).status_code == 403


def test_nginx_passes_the_stream_unbuffered():
    conf = (Path(__file__).resolve().parents[2] / "deploy" / "nginx" / "default.conf").read_text(
        encoding="utf-8"
    )
    block = conf[conf.index("location = /api/v1/monitoring/stream") :]
    block = block[: block.index("}")]
    assert "proxy_buffering off" in block and "proxy_read_timeout" in block
    assert "proxy_set_header" not in block  # would drop the server block's Host / X-Forwarded-For


# ---------- Code review of #148 (30 Nov): fixed before going live ----------
async def test_a_decision_whose_answer_is_lost_is_still_audited(client, mon, monkeypatch):
    """Monitoring may have unlocked the laptop and then answered too late."""
    _, mine, _ = await _team()
    mon.requests = [{"id": 7, **_row(mine), "decision": None}]
    await login(client, "boss@kjsindia.com")
    real = svc.call

    async def lost(method, path, **kw):
        if method == "POST":
            raise svc.AppError(503, "monitoring_unreachable", "no answer")
        return await real(method, path, **kw)

    monkeypatch.setattr(svc, "call", lost)
    r = await client.post(
        "/api/v1/monitoring/unlock-requests/7/decision", headers=HDR, json={"decision": "approved"}
    )
    assert r.status_code == 503
    async with AsyncSessionLocal() as db:
        actions = list(
            (await db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "unlock_request"))).all()
        )
    assert actions == ["monitoring.unlock_approved_sent"]  # sent, but no answer: not recorded as done


async def test_no_database_connection_is_held_while_monitoring_answers(mon, monkeypatch):
    """A hanging monitoring server must not use up the CRM's connections."""
    boss, mine, _ = await _team()
    mon.requests = [{"id": 7, **_row(mine), "decision": None}]
    held: list[tuple[str, bool]] = []
    real = svc.call
    async with AsyncSessionLocal() as db:

        async def spy(method, path, **kw):
            held.append((path, db.in_transaction()))
            return await real(method, path, **kw)

        monkeypatch.setattr(svc, "call", spy)
        user = await db.get(User, boss.id)  # like the login check, which opens the transaction
        for run in (
            lambda: svc.live(db, user),
            lambda: svc.alerts(db, user),
            lambda: svc.unlock_requests(db, user),
            lambda: svc.daily(db, user, str(mine.id), date(2026, 11, 30)),
            lambda: svc.daily(db, user, str(user.id), date(2026, 11, 30)),
            lambda: svc.decide(db, user, 7, "approved", None),
        ):
            await db.scalar(select(User.id))  # a transaction is open when each one starts
            await run()
    assert len(held) == 7 and not any(h for _, h in held), held


async def test_a_resolved_alert_rings_no_bell(client, mon):
    boss, mine, _ = await _team()
    done = {**_alert(20, "lock.requested", mine), "resolved_at": "2026-11-28T09:05:00+00:00"}
    mon.alerts = [done]
    async with AsyncSessionLocal() as db:
        assert (await svc.alerts_catchup(db))["rung"] == 0
    assert await _bells(boss.id) == []


async def test_the_catch_up_never_looks_back_further_than_its_limit(mon):
    """The area was off for two weeks: no flood about old days when it comes back."""
    async with AsyncSessionLocal() as db:
        db.add(
            MonitoringLinkState(
                key="alerts_checked_at", value=(datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
            )
        )
        await db.commit()
        await svc.alerts_catchup(db)
    since = datetime.fromisoformat(mon.calls[-1].url.params["since"])
    age = datetime.now(timezone.utc) - since
    assert timedelta(hours=11, minutes=59) < age < timedelta(hours=12, minutes=5)


# ---------- Employee Monitoring, step 1: bells that clear, the answer for the employee, the menu badge ----------
def _lock_alert(id_: int, kind: str, u: User, request: int, resolved: bool = False) -> dict:
    return {
        **_alert(id_, kind, u),
        "data": {"unlock_request_id": request},
        "resolved_at": "2026-11-30T10:00:00+00:00" if resolved else None,
    }


async def _push(client, **body):
    r = await client.post(PUSH, headers={"x-api-key": FEED_KEY}, json=body)
    assert r.status_code == 200, r.text
    return r.json()


async def test_a_settled_request_clears_the_bell_of_everyone_who_got_it(client, mon):
    boss, mine, _ = await _team()
    await make_user("admin@kjsindia.com", role="admin")
    async with AsyncSessionLocal() as db:
        admin = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
    await _push(
        client,
        alerts=[
            _lock_alert(40, "lock.requested", mine, 7),
            _lock_alert(41, "lock.escalated", mine, 7),
            _lock_alert(42, "lock.requested", mine, 8),
        ],
    )
    q: asyncio.Queue = asyncio.Queue()
    svc._listeners.add(q)
    try:
        await _push(
            client,
            alerts=[
                _lock_alert(40, "lock.requested", mine, 7, True),
                _lock_alert(41, "lock.escalated", mine, 7, True),
            ],
        )
    finally:
        svc._listeners.discard(q)
    for u in (boss, admin):
        left = [b.link for b in await _bells(u.id) if b.read_at is None]
        assert left == [f"/admin/monitoring?employee={mine.id}&request=8"]  # the other request still waits
    got = set()
    while not q.empty():
        got.add(q.get_nowait())
    assert "bell" in got  # bells on screen look again at once


async def test_the_catch_up_clears_what_a_lost_push_missed(client, mon):
    boss, mine, _ = await _team()
    await _push(client, alerts=[_lock_alert(43, "lock.requested", mine, 9)])
    mon.alerts = [_lock_alert(43, "lock.requested", mine, 9, True)]
    async with AsyncSessionLocal() as db:
        await svc.alerts_catchup(db)
    assert [b.read_at is None for b in await _bells(boss.id)] == [False]


@pytest.mark.parametrize(
    "decision, told", [("approved", True), ("rejected", True), ("released", False), (None, False)]
)
async def test_the_employee_hears_the_answer_once(client, mon, decision, told):
    _, mine, _ = await _team()
    for _ in range(2):  # a push may come twice
        await _push(client, unlock_requests=[{"id": 11, "employee_id": str(mine.id), "decision": decision}])
    bells = await _bells(mine.id)
    assert len(bells) == (1 if told else 0)
    if told:
        assert decision in bells[0].title and bells[0].link == "/employee/monitoring?request=11"


@pytest.mark.parametrize(
    "bad",
    [
        {"id": 1, "employee_id": "abc", "decision": "approved"},
        {"id": "x", "employee_id": "1", "decision": "approved"},
        {"id": 1, "employee_id": "99999999999", "decision": "approved"},
        "nonsense",
        {},
    ],
)
async def test_a_bad_answer_is_ignored(client, mon, bad):
    await _push(client, unlock_requests=[bad])


async def test_the_employee_is_not_told_while_the_area_is_admin_only(client, mon, monkeypatch):
    _, mine, _ = await _team()
    monkeypatch.setenv("KJS__MODULES__MONITORING", "admin")
    ini.reload_now()
    await _push(client, unlock_requests=[{"id": 12, "employee_id": str(mine.id), "decision": "approved"}])
    assert await _bells(mine.id) == []


async def test_the_badge_counts_only_what_the_person_may_see(client, mon):
    _, mine, other = await _team()
    await make_user("admin@kjsindia.com", role="admin")
    mon.requests = [{"id": 1, **_row(mine)}, {"id": 2, **_row(other)}]
    mon.alerts = [
        _alert(1, "agent.tampered", mine),
        _alert(2, "agent.offline", other),
        _alert(3, "lock.requested", mine),
        _alert(4, "lock.escalated", mine),
        _alert(5, "lock.rejected", mine),
    ]
    await login(client, "boss@kjsindia.com")
    assert (await client.get("/api/v1/monitoring/summary")).json() == {"waiting": 1, "alerts": 2}
    await login(client, "admin@kjsindia.com")
    assert (await client.get("/api/v1/monitoring/summary")).json() == {"waiting": 2, "alerts": 3}
    await login(client, "mine@kjsindia.com")
    assert (await client.get("/api/v1/monitoring/summary")).status_code == 403


async def test_the_badge_shows_only_the_part_you_hold(client, mon):
    await _person("viewer@kjsindia.com", permissions=["leads.view", "monitoring.view"])
    await login(client, "viewer@kjsindia.com")
    assert (await client.get("/api/v1/monitoring/summary")).json() == {"waiting": None, "alerts": 0}


async def test_the_badge_is_a_clear_503_when_monitoring_is_down_and_404_when_off(client, mon, monkeypatch):
    await _team()
    await login(client, "boss@kjsindia.com")
    mon.down = True
    assert (await client.get("/api/v1/monitoring/summary")).status_code == 503
    monkeypatch.setenv("KJS__MODULES__MONITORING", "off")
    ini.reload_now()
    assert (await client.get("/api/v1/monitoring/summary")).status_code == 404


def test_the_name_is_employee_monitoring_everywhere_people_see_it():
    root = Path(__file__).resolve().parents[2]
    seen = [
        "backend/app/services/monitoring_service.py",
        "backend/app/services/monitoring_link_service.py",
        "backend/app/core/permissions.py",
        "frontend/src/shells/portal/SidebarNav.tsx",
        "frontend/src/app/[locale]/(admin)/admin/monitoring/page.tsx",
        "frontend/src/features/monitoring/TeamToday.tsx",
        "frontend/src/features/monitoring/OneEmployee.tsx",
        "frontend/src/features/monitoring/Reports.tsx",
        "frontend/src/features/monitoring/Laptops.tsx",
        "frontend/src/app/[locale]/(employee)/employee/monitoring/page.tsx",
    ]
    for f in seen:
        assert "laptop monitoring" not in (root / f).read_text(encoding="utf-8").lower(), f


def test_the_host_nginx_is_told_not_to_hold_the_stream_back():
    conf = (Path(__file__).resolve().parents[2] / "deploy/nginx/default.conf").read_text(encoding="utf-8")
    block = conf.split("location = /api/v1/monitoring/stream {")[1].split("}")[0]
    assert "proxy_pass_header X-Accel-Buffering;" in block


# ---------- Review of #161 ----------
async def test_an_older_cleared_tamper_alert_never_clears_a_newer_ones_bell(client, mon):
    boss, mine, _ = await _team()
    await _push(client, alerts=[_alert(51, "agent.tampered", mine)])
    mon.alerts = [
        _alert(51, "agent.tampered", mine),
        {**_alert(50, "agent.tampered", mine), "resolved_at": "2026-11-30T10:00:00+00:00"},
    ]
    async with AsyncSessionLocal() as db:
        await svc.alerts_catchup(db)
    assert [b.read_at is None for b in await _bells(boss.id)] == [True]
    await _push(
        client, alerts=[{**_alert(51, "agent.tampered", mine), "resolved_at": "2026-11-30T10:05:00+00:00"}]
    )
    assert [b.read_at is None for b in await _bells(boss.id)] == [False]


async def test_a_settled_request_is_not_emailed_any_more(client, mon):
    boss, mine, _ = await _team()
    await _push(client, alerts=[_lock_alert(60, "lock.requested", mine, 20)])
    await _push(client, alerts=[_lock_alert(60, "lock.requested", mine, 20, True)])
    assert [b.email_status for b in await _bells(boss.id)] == ["skipped"]


async def test_the_badge_and_the_page_count_the_same_requests(client, mon):
    boss, mine, _ = await _team()
    mon.requests = [{"id": 1, **_row(mine)}]
    await login(client, "boss@kjsindia.com")
    await client.get("/api/v1/monitoring/unlock-requests")
    page = dict(mon.calls[-1].url.params)
    await client.get("/api/v1/monitoring/summary")
    badge = [dict(c.url.params) for c in mon.calls if c.url.path.endswith("/unlock-requests")][-1]
    assert badge == page


@pytest.mark.parametrize("emp", ["99999999999", "\u00b2", "abc", None])
async def test_an_odd_employee_id_in_an_alert_never_fails_the_push(client, mon, emp):
    await make_user("admin@kjsindia.com", role="admin")
    r = await _push(client, alerts=[{**_alert(70, "lock.requested", None), "employee_id": emp}])
    assert r["rung"] == 1  # the admins still hear it
