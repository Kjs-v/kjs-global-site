"""Lead harvesting (backlog R147): the lead platform worked from the portal through /api/v1/lead-harvest.

A fake lead platform (httpx.MockTransport) stands in for the real one: it checks the signature exactly as the lead
platform does (lead/backend/app/leads/auth.py) and answers like it."""

import json
import time

import httpx
import pytest
from sqlalchemy import select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.services import lead_harvest_service as svc
from tests.conftest import HDR, make_user, signed_in

SECRET = "s" * 40
URL = "/api/v1/lead-harvest"
ALL = ["harvest.view", "harvest.work", "harvest.manage"]


class FakePlatform:
    """Records each call, checks its signature, answers with `answer(request)` or a plain list of leads."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.answer = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        h = request.headers
        ts = int(h["x-portal-timestamp"])
        path = request.url.raw_path.decode()  # path and query, exactly as sent
        expected = svc.sign_as(
            SECRET, request.method, path, request.content, ts, h["x-portal-user"], h["x-portal-role"]
        )
        if h.get("x-portal-signature") != expected or abs(time.time() - ts) > 300:
            return httpx.Response(401, json={"detail": "Bad signature"})
        if self.answer:
            return self.answer(request)
        return httpx.Response(200, json={"items": [{"id": 1, "name": "Gulf Foods"}], "total": 1})


@pytest.fixture
def platform(monkeypatch):
    fake = FakePlatform()
    monkeypatch.setattr(settings, "LEAD_AGENT_SECRET", SECRET)
    monkeypatch.setattr(settings, "LEAD_PLATFORM_URL", "http://leads.test")
    monkeypatch.setattr(
        svc,
        "_client",
        lambda: httpx.AsyncClient(base_url="http://leads.test", transport=httpx.MockTransport(fake.handler)),
    )
    monkeypatch.setenv("KJS__MODULES__LEAD_HARVEST", "on")
    ini.reload_now()
    return fake


async def _audit() -> list[AuditLog]:
    async with AsyncSessionLocal() as db:
        return list((await db.scalars(select(AuditLog).where(AuditLog.entity_type == "lead_harvest"))).all())


# ---------- Reading and writing as the person ----------
async def test_reading_goes_through_signed_as_the_person(client, platform):
    me = await signed_in(client, "asha@kjs.example", permissions=["harvest.view"])
    r = await client.get(f"{URL}/api?category=prospect&min_score=40&q=caf%C3%A9%20soluble")
    assert r.status_code == 200 and r.json()["total"] == 1
    sent = platform.calls[0]
    assert sent.url.raw_path.decode() == "/api/leads?category=prospect&min_score=40&q=caf%C3%A9%20soluble"
    assert sent.headers["x-portal-user"] == f"kjs:{me.id}"
    assert sent.headers["x-portal-role"] == "sales"  # without harvest.manage: their own and unassigned leads
    assert await _audit() == []  # reading is not audited


async def test_a_manager_is_a_manager_on_the_lead_platform(client, platform):
    await signed_in(client, "boss@kjs.example", permissions=ALL)
    assert (await client.get(f"{URL}/api/tasks")).status_code == 200
    assert platform.calls[0].headers["x-portal-role"] == "manager"
    assert platform.calls[0].url.path == "/api/leads/tasks"


async def test_a_change_is_passed_on_and_audited(client, platform):
    platform.answer = lambda req: httpx.Response(200, json={"id": 5, "seen": json.loads(req.content)})
    me = await signed_in(client, "asha@kjs.example", permissions=["harvest.view", "harvest.work"])
    body = {"type": "note", "body": "Wants a price list"}
    r = await client.post(f"{URL}/api/5/activities", json=body, headers=HDR)
    assert r.status_code == 200 and r.json()["seen"] == body
    assert platform.calls[0].method == "POST" and platform.calls[0].url.path == "/api/leads/5/activities"
    (row,) = await _audit()
    assert (row.actor_id, row.action, row.entity_id) == (me.id, "lead_harvest.post", "/5/activities")


async def test_delete_and_no_content(client, platform):
    platform.answer = lambda req: httpx.Response(204)
    await signed_in(client, "boss@kjs.example", permissions=ALL)
    r = await client.delete(f"{URL}/api/blocklist/3", headers=HDR)
    assert r.status_code == 204 and platform.calls[0].method == "DELETE"


async def test_the_csv_export_comes_through_as_a_file(client, platform):
    platform.answer = lambda req: httpx.Response(
        200, content=b"name,country\nGulf Foods,AE\n", headers={"content-type": "text/csv"}
    )
    me = await signed_in(client, "asha@kjs.example", permissions=["harvest.view", "leads.download"])
    r = await client.get(f"{URL}/api/export.csv?country=AE&q=a%00b")
    assert r.status_code == 200 and r.text.startswith("name,country")
    assert (
        r.headers["content-type"].startswith("text/csv") and "leads.csv" in r.headers["content-disposition"]
    )
    (row,) = await _audit()  # contacts left the portal: who, and with which filters
    assert (row.actor_id, row.action) == (me.id, "lead_harvest.exported")
    assert row.after["filters"] == {"country": "AE", "q": "ab"}


@pytest.mark.parametrize(
    "path", ["export.csv", "export.csv/", "/export.csv", "./export.csv", "%2e/export.csv"]
)
async def test_the_csv_export_needs_leads_download(client, platform, path):
    await signed_in(client, "boss@kjs.example", permissions=ALL)  # even a harvest manager
    r = await client.get(f"{URL}/api/{path}")
    assert r.status_code in (403, 404)
    if path == "export.csv":
        assert r.status_code == 403 and r.json()["details"]["needs"] == "leads.download"
    assert platform.calls == [] and await _audit() == []


# ---------- Allowed and forbidden ----------
async def test_without_harvest_view_nothing_is_passed_on(client, platform):
    await signed_in(client, "other@kjs.example")
    r = await client.get(f"{URL}/api")
    assert r.status_code == 403 and r.json()["details"]["needs"] == "harvest.view"
    assert platform.calls == []


async def test_view_only_cannot_change_anything(client, platform):
    await signed_in(client, "viewer@kjs.example", permissions=["harvest.view"])
    r = await client.patch(f"{URL}/api/5", json={"status": "contacted"}, headers=HDR)
    assert r.status_code == 403 and r.json()["details"]["needs"] == "harvest.work"
    assert platform.calls == []


async def test_not_logged_in(client, platform):
    assert (await client.get(f"{URL}/api")).status_code == 401
    assert (await client.get(f"{URL}/people")).status_code == 401


async def test_a_change_without_the_csrf_header_is_refused(client, platform):
    await signed_in(client, "boss@kjs.example", permissions=ALL)
    assert (await client.post(f"{URL}/api/tasks", json={})).status_code == 403
    assert platform.calls == []


async def test_404_when_the_area_is_off(client, platform, monkeypatch):
    await signed_in(client, "boss@kjs.example", permissions=ALL)
    monkeypatch.setenv("KJS__MODULES__LEAD_HARVEST", "off")
    ini.reload_now()
    assert (await client.get(f"{URL}/api")).status_code == 404
    assert platform.calls == []


async def test_503_until_it_is_set_up(client, platform, monkeypatch):
    await signed_in(client, "boss@kjs.example", permissions=ALL)
    monkeypatch.setattr(settings, "LEAD_PLATFORM_URL", "")
    r = await client.get(f"{URL}/api")
    assert r.status_code == 503 and r.json()["code"] == "harvest_not_set_up"
    monkeypatch.setattr(settings, "LEAD_PLATFORM_URL", "http://leads.test")
    monkeypatch.setattr(settings, "LEAD_AGENT_SECRET", "short")
    assert (await client.get(f"{URL}/api")).json()["code"] == "harvest_not_set_up"


def test_only_lead_paths_can_be_reached():
    assert svc._target("", "") == "/api/leads"
    assert svc._target("tasks/3/runs", "") == "/api/leads/tasks/3/runs"
    for bad in (
        "../internal/agent/tasks",
        "a/../../x",
        "a//b",
        "x?y",
        "a b",
        "%2e%2e",
        "./export.csv",
        "x/./y",
        "x/.",
    ):
        with pytest.raises(Exception) as e:
            svc._target(bad, "")
        assert e.value.status_code == 404


# ---------- The lead platform's answers ----------
async def test_its_refusals_come_back_in_the_portal_shape(client, platform):
    await signed_in(client, "asha@kjs.example", permissions=["harvest.view", "harvest.work"])
    platform.answer = lambda req: httpx.Response(403, json={"detail": "Managers only"})
    r = await client.post(f"{URL}/api/tasks", json={}, headers=HDR)
    assert (
        r.status_code == 403
        and r.json()["code"] == "harvest_forbidden"
        and r.json()["message"] == "Managers only"
    )
    platform.answer = lambda req: httpx.Response(
        422, json={"detail": [{"loc": ["body", "name"], "msg": "Field required", "type": "missing"}]}
    )
    r = await client.post(f"{URL}/api/tasks", json={}, headers=HDR)
    assert r.status_code == 422 and "name: Field required" in r.json()["message"]
    assert await _audit() == []  # refused changes are not audited


@pytest.mark.parametrize("trouble", ["down", "500", "401"])
async def test_trouble_on_its_side_is_a_503(client, platform, trouble):
    await signed_in(client, "asha@kjs.example", permissions=["harvest.view"])

    def answer(req):
        if trouble == "down":
            raise httpx.ConnectError("refused", request=req)
        return httpx.Response(int(trouble), json={"detail": "x"})

    platform.answer = answer
    r = await client.get(f"{URL}/api")
    assert r.status_code == 503 and r.json()["code"] == "harvest_unreachable"


async def test_a_too_big_body_is_stopped_before_it_is_sent(client, platform):
    await signed_in(client, "boss@kjs.example", permissions=ALL)

    async def chunks():
        for _ in range(60):
            yield b"x" * 64 * 1024  # 3.75 MB in all, no Content-Length

    r = await client.post(f"{URL}/api/fair-contacts", content=chunks(), headers=HDR)
    assert r.status_code == 413 and platform.calls == []


# ---------- People ----------
async def test_people_lists_who_can_work_leads(client, platform):
    boss = await signed_in(client, "boss@kjs.example", permissions=ALL)
    asha = await make_user("asha@kjs.example", permissions=["harvest.view", "harvest.work"])
    await make_user("viewer@kjs.example", permissions=["harvest.view"])
    names = {p["id"]: p["manager"] for p in (await client.get(f"{URL}/people")).json()}
    assert names == {f"kjs:{boss.id}": True, f"kjs:{asha.id}": False}
