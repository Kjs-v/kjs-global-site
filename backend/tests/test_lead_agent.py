"""Buyer records from the KJS lead platform (backlog R146): the signed endpoint, its duplicate rules, the status line
and the "Lead agent" source on the Leads page."""

import json
import time

import pytest
from sqlalchemy import select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.core.service_key import lead_agent_signature
from app.models.audit import AuditLog
from app.models.batch import BuyerRecord, RecordList
from tests.conftest import HDR, signed_in

PATH = "/api/v1/integrations/lead-agent/records"
SECRET = "s" * 40


@pytest.fixture(autouse=True)
def switched_on(monkeypatch):
    monkeypatch.setattr(settings, "LEAD_AGENT_SECRET", SECRET)
    monkeypatch.setenv("KJS__MODULES__LEAD_AGENT", "on")
    ini.reload_now()
    yield


def _lead(key="la:1", **over) -> dict:
    lead = {
        "external_key": key,
        "company": "Gulf Foods Trading LLC",
        "contact_name": "Purchase Manager",
        "email": "purchase@gulffoods.example",
        "phone": "+971 4 123 4567",
        "country": "United Arab Emirates",
        "website": "https://gulffoods.example",
        "products": ["instant coffee"],
        "notes": "Score 78 · importer · instant coffee",
    }
    lead.update(over)
    return lead


async def _send(client, leads, *, ts=None, secret=SECRET, sign=True, list_name="Wafer importers UAE"):
    body = json.dumps({"list_name": list_name, "leads": leads}).encode()
    ts = int(time.time()) if ts is None else ts
    headers = {"content-type": "application/json", "x-lead-agent-timestamp": str(ts)}
    if sign:
        headers["x-lead-agent-signature"] = lead_agent_signature(secret, ts, "POST", PATH, body)
    return await client.post(PATH, content=body, headers=headers)


async def _records() -> list[BuyerRecord]:
    async with AsyncSessionLocal() as db:
        return list((await db.scalars(select(BuyerRecord).order_by(BuyerRecord.id))).all())


# ---------- The signed endpoint ----------
async def test_signed_call_saves_records_as_lead_agent(client):
    r = await _send(
        client, [_lead(), _lead("la:2", company="Second Co", email="info@second.example", phone="")]
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["added"] == 2 and [x["status"] for x in body["results"]] == ["added", "added"]
    recs = await _records()
    assert [x.source for x in recs] == ["lead_agent", "lead_agent"]
    assert [x.external_key for x in recs] == ["la:1", "la:2"]
    assert recs[0].category == "coffee" and recs[0].status == "new"  # auto-assign picks it up like an import
    assert body["results"][0]["record_id"] == recs[0].id
    async with AsyncSessionLocal() as db:
        lst = await db.get(RecordList, body["list_id"])
        assert lst.name == "Lead agent: Wafer importers UAE" and lst.rows == 2 and lst.uploaded_by is None
        audit = (
            await db.scalars(select(AuditLog).where(AuditLog.action == "records.received_from_agent"))
        ).all()
        assert len(audit) == 1 and audit[0].after["added"] == 2 and audit[0].actor_id is None


async def test_same_lead_twice_is_saved_once(client):
    assert (await _send(client, [_lead()])).json()["added"] == 1
    again = (await _send(client, [_lead()])).json()
    assert again["results"][0]["status"] == "duplicate" and again["results"][0]["reason"] == "already sent"
    assert again["list_id"] is None  # no empty record list left behind
    # Twice in one call: saved once
    both = (await _send(client, [_lead("la:9", company="X Co", email="a@x.example")] * 2)).json()
    assert [x["status"] for x in both["results"]] == ["added", "duplicate"]
    assert len(await _records()) == 2


async def test_buyer_already_imported_is_a_duplicate(client):
    await _send(client, [_lead()])
    # Another lead-platform id, but the same company and email: the import's own rule
    r = (await _send(client, [_lead("la:77")])).json()
    assert r["results"][0] == {
        "external_key": "la:77",
        "status": "duplicate",
        "reason": "already imported",
        "record_id": None,
    }


async def test_refused_leads_say_why(client):
    r = (
        await _send(
            client,
            [
                _lead("", company="No key"),
                _lead("la:3", email="", phone=""),
                _lead(
                    "la:4", company="Wafer Co", email="w@wafer.example", products=["wafers"]
                ),  # no such category
                _lead("la:5", company="Ok Co", email="ok@ok.example", website="javascript:alert(1)"),
            ],
        )
    ).json()
    assert [x["status"] for x in r["results"]] == ["refused", "refused", "refused", "added"]
    assert r["results"][1]["reason"] == "no email or phone"
    assert r["results"][2]["reason"] == "unknown category 'wafers'"
    assert (await _records())[0].website == ""  # only http(s) links are kept


async def test_category_map_comes_from_the_ini(client, monkeypatch):
    monkeypatch.setenv("KJS__LEAD_AGENT__CATEGORY_MAP", "wafers:coffee")
    ini.reload_now()
    r = (await _send(client, [_lead(products=["wafers"])])).json()
    assert r["results"][0]["status"] == "added" and (await _records())[0].category == "coffee"


async def test_too_many_leads_in_one_call(client, monkeypatch):
    monkeypatch.setenv("KJS__LEAD_AGENT__MAX_LEADS_PER_CALL", "2")
    ini.reload_now()
    r = await _send(client, [_lead(f"la:{i}", email=f"{i}@x.example") for i in range(3)])
    assert r.status_code == 422 and r.json()["code"] == "too_many_leads"
    assert await _records() == []


async def test_unsigned_wrong_and_old_calls_are_refused(client):
    assert (await _send(client, [_lead()], sign=False)).status_code == 401
    assert (await _send(client, [_lead()], secret="w" * 40)).status_code == 401
    old = await _send(client, [_lead()], ts=int(time.time()) - 3600)
    assert old.status_code == 401 and old.json()["code"] == "signature_expired"
    # A signed body that was changed on the way
    ts = int(time.time())
    sig = lead_agent_signature(SECRET, ts, "POST", PATH, b'{"leads": []}')
    r = await client.post(
        PATH,
        content=json.dumps({"leads": [_lead()]}).encode(),
        headers={"x-lead-agent-timestamp": str(ts), "x-lead-agent-signature": sig},
    )
    assert r.status_code == 401
    assert await _records() == []


async def test_closed_without_a_secret_and_404_when_off(client, monkeypatch):
    monkeypatch.setattr(settings, "LEAD_AGENT_SECRET", "")
    r = await _send(client, [_lead()], secret="")
    assert r.status_code == 503 and r.json()["code"] == "feed_not_configured"
    monkeypatch.setattr(settings, "LEAD_AGENT_SECRET", SECRET)
    monkeypatch.setenv("KJS__MODULES__LEAD_AGENT", "off")
    ini.reload_now()
    r = await _send(client, [_lead()])
    assert r.status_code == 404 and r.json()["code"] == "module_off"
    monkeypatch.setenv(
        "KJS__MODULES__LEAD_AGENT", "admin"
    )  # the pilot: the feed runs, the page bits admins-only
    ini.reload_now()
    assert (await _send(client, [_lead()])).status_code == 200


async def test_a_staff_login_is_not_enough(client):
    await signed_in(client, "boss@kjsindia.com", permissions=["leads.view", "records.lead_agent"])
    r = await client.post(PATH, json={"leads": [_lead()]}, headers=HDR)
    assert r.status_code == 401


# ---------- Status line (records.lead_agent) ----------
async def test_status_allowed_and_forbidden(client):
    await _send(client, [_lead(), _lead("la:2", company="B", email="b@b.example")])
    await signed_in(client, "e@kjsindia.com")  # leads.view only
    assert (await client.get("/api/v1/lead-agent/status")).status_code == 403
    await signed_in(client, "m@kjsindia.com", permissions=["leads.view", "records.lead_agent"])
    r = await client.get("/api/v1/lead-agent/status")
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["added"] == 2 and s["waiting"] == 2 and s["days"] == 7 and s["last_received_at"]


# ---------- The Leads page's "Lead agent" source ----------
async def test_leads_page_lists_only_agent_records_with_their_tag(client, monkeypatch):
    await _send(client, [_lead()])
    async with AsyncSessionLocal() as db:  # an imported record next to it
        lst = RecordList(name="file.xlsx", rows=1)
        db.add(lst)
        await db.flush()
        db.add(BuyerRecord(list_id=lst.id, category="coffee", company="Imported Co", email="i@imp.example"))
        await db.commit()
    perms = ["leads.view", "leads.view_all", "records.lead_agent"]
    await signed_in(client, "boss@kjsindia.com", permissions=perms)
    everything = (await client.get("/api/v1/admin/leads-hub")).json()["rows"]
    assert sorted((r["company"], r["source"]) for r in everything) == [
        ("Gulf Foods Trading LLC", "lead_agent"),
        ("Imported Co", ""),
    ]
    agent = (await client.get("/api/v1/admin/leads-hub?source=lead_agent")).json()
    assert [r["company"] for r in agent["rows"]] == ["Gulf Foods Trading LLC"] and agent["total"] == 1
    monkeypatch.setenv("KJS__MODULES__LEAD_AGENT", "off")
    ini.reload_now()
    r = await client.get("/api/v1/admin/leads-hub?source=lead_agent")
    assert r.status_code == 404 and r.json()["code"] == "module_off"


# ---------- Review fixes ----------
async def test_a_long_key_is_refused_never_cut(client):
    # Two keys equal in their first 60 characters must never become one lead
    base = "la:" + "x" * 57  # 60 characters
    r = (await _send(client, [_lead(base + "1"), _lead(base + "2", company="B", email="b@b.example")])).json()
    assert [x["status"] for x in r["results"]] == ["refused", "refused"]
    assert r["results"][0]["reason"] == "external_key longer than 60 characters"
    assert (await _send(client, [_lead(base)])).json()["results"][0]["status"] == "added"  # 60 is fine


async def test_a_big_body_without_content_length_is_stopped(client):
    # Sent in chunks (no Content-Length): refused once it passes 1 MB, before any signature or JSON work
    async def chunks():
        for _ in range(40):
            yield b"x" * 64 * 1024  # 2.5 MB in all

    ts = str(int(time.time()))
    r = await client.post(
        PATH, content=chunks(), headers={"x-lead-agent-timestamp": ts, "x-lead-agent-signature": "a" * 64}
    )
    assert r.status_code == 413 and r.json()["code"] == "too_large"


async def test_a_signed_body_that_is_not_json_is_a_clear_422(client):
    ts = int(time.time())
    body = b"not json"
    r = await client.post(
        PATH,
        content=body,
        headers={
            "x-lead-agent-timestamp": str(ts),
            "x-lead-agent-signature": lead_agent_signature(SECRET, ts, "POST", PATH, body),
        },
    )
    assert r.status_code == 422 and r.json()["code"] == "bad_request"


async def test_without_the_permission_nobody_learns_which_records_the_agent_sent(client):
    await _send(client, [_lead()])
    perms = ["leads.view", "leads.view_all", "leads.assign", "leads.download"]
    await signed_in(client, "boss@kjsindia.com", permissions=perms)
    rows = (await client.get("/api/v1/admin/leads-hub")).json()["rows"]
    assert [(r["company"], r["source"]) for r in rows] == [
        ("Gulf Foods Trading LLC", "")
    ]  # listed, not tagged
    for path in ("", "/export"):  # the page and its Excel
        r = await client.get(f"/api/v1/admin/leads-hub{path}?source=lead_agent")
        assert r.status_code == 403 and r.json()["details"]["needs"] == "records.lead_agent"


async def test_a_nul_character_never_blocks_the_other_leads(client):
    leads = [
        _lead(
            "la:1", company="Gulf\x00 Foods", notes="Score\x00 78\nline 2", products=["instant\x00 coffee"]
        ),
        _lead("la:\x002", company="Bad Key Co", email="k@key.example"),
        _lead("la:3", company="Third\x0bCo", email="t@third.example"),
    ]
    r = await _send(client, leads, list_name="UAE\x00 list")
    assert r.status_code == 200, r.text
    assert [x["status"] for x in r.json()["results"]] == ["added", "refused", "added"]
    first, third = await _records()
    assert (first.company, first.notes, first.category) == ("Gulf Foods", "Score 78\nline 2", "coffee")
    assert (third.external_key, third.company) == ("la:3", "Third Co")  # a vertical tab is a space
