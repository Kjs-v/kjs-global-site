"""Employee Monitoring, Laptops and alerts: who sees and who may change, and what is recorded."""

import json

import httpx
import pytest
from sqlalchemy import select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.user import User
from app.services import monitoring_link_service as link
from tests.conftest import login, make_user
from tests.test_monitoring_team import _person

URL = "/api/v1/monitoring/laptops"
TOKEN = "secret-enroll-token"
H = {"X-Requested-With": "kjs"}  # every save needs it


class FakeMonitoring:
    def __init__(self):
        self.calls, self.status, self.devices = [], 200, []

    def __call__(self, r):
        if r.url.path.endswith("/push"):
            return httpx.Response(200, json={})
        self.calls.append(r)
        if self.status == 0:
            raise httpx.ConnectError("down")
        if self.status != 200:
            return httpx.Response(self.status, json={"detail": "no"})
        if r.url.path.endswith("/devices"):
            return httpx.Response(200, json={"devices": self.devices, "screenshot_interval_min": 10})
        if r.url.path.endswith("/enroll-tokens"):
            return httpx.Response(
                200,
                json={
                    "enroll_token": TOKEN,
                    "install_command": f"install {TOKEN}",
                    "expires_at": "2026-12-04T00:00:00Z",
                    "crm_employee_id": json.loads(r.content)["crm_employee_id"],
                },
            )
        return httpx.Response(200, json={"ok": True})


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


async def _admin_in(client) -> int:
    await make_user("admin@kjsindia.com", role="admin")
    await login(client, "admin@kjsindia.com")
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == "admin@kjsindia.com"))


async def _log():
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(
                select(AuditLog).where(AuditLog.action.like("monitoring.%")).order_by(AuditLog.id)
            )
        ).all()


def _device(u, **over):
    return {
        "id": 1,
        "employee_id": str(u.id),
        "name": u.name,
        "hostname": "LAP",
        "state": "WORKING",
        "online": True,
        "revoked_at": None,
        **over,
    }


async def test_admins_see_all_managers_only_their_people(client, mon):
    boss = await _person(
        "boss@kjsindia.com", permissions=["leads.view", "monitoring.view", "monitoring.approve"]
    )
    mine, other = (
        await _person("mine@kjsindia.com", reporting_to=boss.id),
        await _person("other@kjsindia.com"),
    )
    mon.devices = [_device(mine), _device(other, id=2)]
    await login(client, "boss@kjsindia.com")
    b = (await client.get(URL)).json()
    assert [x["id"] for x in b["laptops"]] == [1] and b["may_change"] is False
    await _admin_in(client)
    b = (await client.get(URL)).json()
    assert (
        [x["id"] for x in b["laptops"]] == [1, 2]
        and b["may_change"] is True
        and b["screenshot_interval_min"] == 10
    )


@pytest.mark.parametrize("status", [0, 500])
async def test_the_page_says_when_the_server_is_down(client, mon, status):
    await _admin_in(client)
    mon.status = status
    b = (await client.get(URL)).json()
    assert b["link"] == "down" and b["laptops"] == []


@pytest.mark.parametrize(
    "path, body",
    [(f"{URL}/5/remove", None), ("/api/v1/monitoring/alerts/5/done", None), (URL, {"user_id": 1})],
)
async def test_only_admins_change_anything(client, mon, path, body):
    await _person("boss@kjsindia.com", permissions=["leads.view", "monitoring.view", "monitoring.approve"])
    me = await _person("me@kjsindia.com")
    body = {"user_id": me.id} if body else None
    assert (await client.post(path, json=body, headers=H)).status_code == 401
    for who in ("me@kjsindia.com", "boss@kjsindia.com"):
        await login(client, who)
        r = await client.post(path, json=body, headers=H)
        assert (r.status_code, r.json()["code"]) == (403, "forbidden")
    assert [c for c in mon.calls if c.method == "POST"] == [] and await _log() == []


async def test_changes_are_sent_for_the_logged_in_admin_and_recorded(client, mon):
    me = await _person("me@kjsindia.com")
    admin = await _admin_in(client)
    assert (await client.post(f"{URL}/5/remove", headers=H)).status_code == 200
    assert (await client.post("/api/v1/monitoring/alerts/6/done", headers=H)).status_code == 200
    r = await client.post(URL, json={"user_id": me.id}, headers=H)
    assert r.status_code == 200 and TOKEN in r.json()["install_command"]
    assert "no-store" in r.headers["cache-control"]
    assert [(c.url.path, c.headers["x-actor"]) for c in mon.calls] == [
        ("/api/crm/devices/5/revoke", str(admin)),
        ("/api/crm/alerts/6/resolve", str(admin)),
        ("/api/crm/enroll-tokens", str(admin)),
    ]
    rows = await _log()
    assert [(a.action, a.entity_id) for a in rows] == [
        (f"monitoring.{n}{end}", i)
        for n, i in (("laptop_removed", "5"), ("alert_done", "6"), ("laptop_added", str(me.id)))
        for end in ("_sent", "")
    ]
    assert TOKEN not in str([(a.before, a.after) for a in rows])


@pytest.mark.parametrize(
    "status, code, expect",
    [(403, "not_linked", 403), (404, "not_known_yet", 409), (500, "monitoring_unreachable", 503)],
)
async def test_a_refusal_is_explained(client, mon, status, code, expect):
    me = await _person("me@kjsindia.com")
    await _admin_in(client)
    mon.status = status
    r = await client.post(URL, json={"user_id": me.id}, headers=H)
    assert (r.status_code, r.json()["code"]) == (expect, code)
    assert [a.action for a in await _log()] == ["monitoring.laptop_added_sent"]  # asked for, not done


@pytest.mark.parametrize("body", [b"<html>", b'{"devices": null}', b'{"devices": ["x"]}', b"[]"])
async def test_a_wrong_answer_never_breaks_anything(client, mon, monkeypatch, body):
    await _admin_in(client)
    monkeypatch.setattr(
        link,
        "_client",
        httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)),
            base_url="http://mon-api:8000",
        ),
    )
    b = (await client.get(URL)).json()
    assert b["link"] == "down" and b["laptops"] == []
    if body == b"<html>":
        assert (await client.post(f"{URL}/5/remove", headers=H)).status_code == 503
    me = await _person("me@kjsindia.com")
    assert (await client.post(URL, json={"user_id": me.id}, headers=H)).status_code == 503
    assert "monitoring.laptop_added" not in [a.action for a in await _log()]


async def test_no_laptop_for_someone_who_left(client, mon):
    gone = await _person("gone@kjsindia.com", status="disabled")
    await _admin_in(client)
    for uid in (gone.id, 999999):
        assert (await client.post(URL, json={"user_id": uid}, headers=H)).status_code == 404
    assert (await client.post(URL, json={"user_id": 99999999999}, headers=H)).status_code == 422
    assert mon.calls == []


async def test_switched_off(client, mon, monkeypatch):
    await _admin_in(client)
    monkeypatch.setenv("KJS__MODULES__MONITORING", "off")
    ini.reload_now()
    assert (await client.get(URL)).status_code == 404
    assert (await client.post(f"{URL}/5/remove", headers=H)).status_code == 404
