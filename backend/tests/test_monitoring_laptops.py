"""Employee Monitoring, Laptops and alerts: who sees and who may change, and what is recorded."""

import json

import httpx
import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.services import monitoring_link_service as link
from tests.conftest import login, signed_in
from tests.helpers.monitoring import use_fake_monitoring
from tests.helpers.monitoring_team import _person

URL = "/api/v1/monitoring/laptops"
TOKEN = "secret-enroll-token"
H = {"X-Requested-With": "kjs"}  # every save needs it


class FakeMonitoring:
    def __init__(self):
        self.calls, self.status, self.devices = [], 200, []
        self.links, self.sent = [], []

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
        if r.url.path.endswith("/enroll-tokens") and r.method == "GET":
            return httpx.Response(200, json=self.links)
        if r.url.path.endswith("/enroll-tokens"):
            sent = json.loads(r.content)
            self.sent.append(sent)
            return httpx.Response(
                200,
                json={
                    "enroll_token": TOKEN,
                    "install_command": f"install {TOKEN}",
                    "expires_at": None if sent.get("valid_hours", 72) is None else "2026-12-04T00:00:00Z",
                    "crm_employee_id": sent["crm_employee_id"],
                },
            )
        return httpx.Response(200, json={"ok": True})


@pytest.fixture
def mon(monkeypatch):
    return use_fake_monitoring(monkeypatch, FakeMonitoring())


async def _admin_in(client) -> int:
    admin = await signed_in(client, "admin@kjsindia.com", role="admin")
    return admin.id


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
    [
        (f"{URL}/5/remove", None),
        (f"{URL}/5/restore", None),
        (f"{URL}/5/lock", {}),
        (f"{URL}/5/unlock", None),
        ("/api/v1/monitoring/alerts/5/done", None),
        (URL, {"user_id": 1}),
        ("/api/v1/monitoring/laptop-links/5/cancel", None),
    ],
)
async def test_only_admins_change_anything(client, mon, path, body):
    await _person("boss@kjsindia.com", permissions=["leads.view", "monitoring.view", "monitoring.approve"])
    me = await _person("me@kjsindia.com")
    body = {"user_id": me.id} if body else body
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


async def test_an_install_link_that_never_expires_or_lasts_custom_hours(client, mon):
    me = await _person("me@kjsindia.com")
    await _admin_in(client)
    r = await client.post(URL, json={"user_id": me.id, "valid_hours": None}, headers=H)
    assert r.status_code == 200 and r.json()["expires_at"] is None
    assert (
        await client.post(URL, json={"user_id": me.id, "valid_hours": 24 * 90}, headers=H)
    ).status_code == 200
    assert (await client.post(URL, json={"user_id": me.id}, headers=H)).status_code == 200
    assert [x["valid_hours"] for x in mon.sent] == [None, 24 * 90, 72]  # left out = 3 days, as before
    for bad in (0, 24 * 365 * 10 + 1):
        assert (
            await client.post(URL, json={"user_id": me.id, "valid_hours": bad}, headers=H)
        ).status_code == 422


async def test_open_install_links_are_listed_for_admins_only_and_can_be_cancelled(client, mon):
    me = await _person("me@kjsindia.com")
    mon.links = [
        {"id": 7, "crm_employee_id": str(me.id), "created_at": "2026-12-01T00:00:00Z", "expires_at": None},
        {
            "id": 8,
            "crm_employee_id": "EMP-X",
            "created_at": "2026-12-01T00:00:00Z",
            "expires_at": "2026-12-04T00:00:00Z",
        },
    ]
    await _person("boss@kjsindia.com", permissions=["leads.view", "monitoring.view", "monitoring.approve"])
    await login(client, "boss@kjsindia.com")
    r = await client.get("/api/v1/monitoring/laptop-links")
    assert (r.status_code, r.json()["code"]) == (403, "forbidden")
    admin = await _admin_in(client)
    r = await client.get("/api/v1/monitoring/laptop-links")
    assert r.status_code == 200
    assert [(x["id"], x["name"], x["expires_at"]) for x in r.json()["links"]] == [
        (7, me.name, None),
        (8, None, "2026-12-04T00:00:00Z"),
    ]
    assert mon.calls[-1].headers["x-actor"] == str(admin)
    assert (await client.post("/api/v1/monitoring/laptop-links/7/cancel", headers=H)).status_code == 200
    assert mon.calls[-1].url.path == "/api/crm/enroll-tokens/7/cancel"
    assert [(a.action, a.entity_id) for a in await _log()] == [
        ("monitoring.link_cancelled_sent", "7"),
        ("monitoring.link_cancelled", "7"),
    ]
    mon.status = 404
    r = await client.post("/api/v1/monitoring/laptop-links/7/cancel", headers=H)
    assert (r.status_code, r.json()["code"]) == (404, "not_found")


async def test_an_admin_restores_a_removed_laptop(client, mon):
    admin = await _admin_in(client)
    assert (await client.post(f"{URL}/5/restore", headers=H)).status_code == 200
    assert [(c.url.path, c.headers["x-actor"]) for c in mon.calls] == [
        ("/api/crm/devices/5/restore", str(admin))
    ]
    mon.status = 409  # added again, or the person's account is not active: the server's reason is shown
    r = await client.post(f"{URL}/5/restore", headers=H)
    assert (r.status_code, r.json()["code"], r.json()["message"]) == (409, "monitoring_conflict", "no")
    assert [a.action for a in await _log()] == [
        "monitoring.laptop_restored_sent",
        "monitoring.laptop_restored",
        "monitoring.laptop_restored_sent",
    ]


async def test_an_admin_locks_and_unlocks_a_laptop(client, mon):
    admin = await _admin_in(client)
    assert (await client.post(f"{URL}/5/lock", json={"message": " Call IT "}, headers=H)).status_code == 200
    assert (await client.post(f"{URL}/5/lock", json={"message": "  "}, headers=H)).status_code == 200
    assert (await client.post(f"{URL}/5/unlock", headers=H)).status_code == 200
    assert [(c.url.path, c.headers["x-actor"]) for c in mon.calls] == [
        ("/api/crm/devices/5/lock", str(admin)),
        ("/api/crm/devices/5/lock", str(admin)),
        ("/api/crm/devices/5/unlock", str(admin)),
    ]
    assert [json.loads(c.content)["message"] for c in mon.calls[:2]] == ["Call IT", None]
    rows = await _log()
    assert [(a.action, a.entity_id) for a in rows] == [
        (f"monitoring.laptop_{n}{end}", "5")
        for n in ("locked", "locked", "unlocked")
        for end in ("_sent", "")
    ]
    assert rows[1].after == {"message": "Call IT"}
    assert (await client.post(f"{URL}/5/lock", json={"message": "x" * 301}, headers=H)).status_code == 422


@pytest.mark.parametrize(
    "status, code, expect", [(403, "not_linked", 403), (409, "monitoring_conflict", 409)]
)
async def test_a_refused_lock_is_explained_and_not_recorded_as_done(client, mon, status, code, expect):
    await _admin_in(client)
    mon.status = status
    r = await client.post(f"{URL}/5/lock", json={}, headers=H)
    assert (r.status_code, r.json()["code"]) == (expect, code)
    assert [a.action for a in await _log()] == ["monitoring.laptop_locked_sent"]
