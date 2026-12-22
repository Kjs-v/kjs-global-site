"""A typed-in lead: no field is a must, but at least leads.ini min_fields (2) must be filled."""

import pytest
from sqlalchemy import func, select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.lead import Lead
from tests.conftest import HDR, signed_in

URL = "/api/v1/employee/leads"


async def _add(client, body: dict):
    return await client.post(URL, json=body, headers=HDR)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "Ravi"},
        {"phone": "+91 90000 11111"},
        {"name": "Ravi", "company": "   ", "message": " \n ", "phone": "  "},  # only spaces = empty
        {"name": "Ravi", "extra": {"GST No": "36ABC"}},  # Extra Info doesn't count
    ],
)
async def test_too_few_fields_is_refused_and_saves_nothing(client, body):
    await signed_in(client, "a@kjs.in")
    r = await _add(client, body)
    assert r.status_code == 422 and "at least 2 fields" in r.text
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count(Lead.id))) == 0


@pytest.mark.parametrize(
    ("body", "shown"),
    [
        ({"name": "Ravi", "country": "India"}, "Ravi"),
        ({"company": "Ravi Traders", "country": "India"}, "Ravi Traders"),
        ({"phone": "+91 90000 11234", "country": "India"}, "Phone ending 1234"),  # never the whole number
        ({"email": "ravi@x.in", "country": "India"}, "ravi@x.in"),
        ({"quantity": "1T", "message": "Coffee"}, "No name"),
    ],
)
async def test_any_two_fields_save_and_every_screen_has_a_name(client, body, shown):
    await signed_in(client, "a@kjs.in", permissions=["leads.view"])
    r = await _add(client, body)
    assert r.status_code == 201, r.text
    lead = r.json()
    assert lead["name"] == body.get("name", "") and lead["display_name"] == shown
    page = (await client.get(f"/api/v1/employee/contacts/{lead['id']}")).json()
    assert page["lead"]["display_name"] == shown
    async with AsyncSessionLocal() as db:  # the database's version of the rule says the same
        assert await db.scalar(select(Lead.display_name).where(Lead.id == lead["id"])) == shown


async def test_a_typed_phone_or_email_must_still_be_valid(client):
    await signed_in(client, "a@kjs.in")
    for bad in ({"phone": "12ab"}, {"phone": "+91"}, {"email": "not-an-email"}):
        assert (await _add(client, {"name": "Ravi", "company": "X"} | bad)).status_code == 422, bad


async def test_leads_without_phone_and_email_stay_separate_buyers(client):
    await signed_in(client, "a@kjs.in")
    ids = [(await _add(client, {"name": "Ravi", "country": "India"})).json()["id"] for _ in range(2)]
    page = (await client.get(f"/api/v1/employee/contacts/{ids[0]}")).json()
    assert [x["id"] for x in page["enquiries"]] == [ids[0]]


async def test_min_fields_comes_from_leads_ini(client, monkeypatch):
    await signed_in(client, "a@kjs.in")
    monkeypatch.setattr(ini.cfg().leads, "min_fields", 3)
    assert (await client.get("/api/v1/auth/me")).json()["limits"]["lead_min_fields"] == 3
    assert (await _add(client, {"name": "Ravi", "country": "India"})).status_code == 422
    assert (await _add(client, {"name": "Ravi", "country": "India", "quantity": "1T"})).status_code == 201


async def test_the_website_form_still_needs_a_name_and_a_phone(client):
    ok = {"name": "Omar", "phone": "+91 98765 43210", "email": "omar@alnoor.ae", "consent": True}
    for blank in ("name", "phone"):
        assert (await client.post("/api/v1/public/leads", json=ok | {blank: ""})).status_code == 422, blank
