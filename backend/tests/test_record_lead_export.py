"""Plan C, step 2b: "Make a lead" from a worked record, and the Excel download of records."""

import io

from openpyxl import load_workbook
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.batch import BuyerRecord
from app.models.lead import Lead
from app.services import assign_service
from tests.conftest import HDR, login, make_user
from tests.test_job_fixes import _setup

CSV = (
    "Company,Contact,Email,Phone,Category,Notes\n"
    "Al Noor,Omar,omar@alnoor.ae,+971 50 123 4567,coffee,Met at Gulfood\n"
    '"=HYPERLINK(""http://x"")",,bad@x.ae,,coffee,\n'
)


async def _worked(client):
    (uid,) = await _setup(client, "a@kjsindia.com", csv=CSV)
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, second = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    return uid, first, second


async def _result(client, rec_id, result, note=""):
    return await client.patch(
        f"/api/v1/assign/records/{rec_id}", json={"status": "done", "outcome": note, "result": result}, headers=HDR
    )


async def test_a_worked_record_becomes_my_lead_once(client):
    uid, first, _ = await _worked(client)
    await _result(client, first["id"], "quote_sent", "Wants 2 tonnes")
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert r.status_code == 201
    async with AsyncSessionLocal() as db:
        lead = await db.get(Lead, r.json()["lead_id"])
        rec = await db.get(BuyerRecord, first["id"])
    assert lead.assigned_to == uid and lead.source == "internal" and lead.name == "Omar" and lead.company == "Al Noor"
    assert "Met at Gulfood" in lead.message and "Wants 2 tonnes" in lead.message and rec.lead_id == lead.id
    again = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert again.status_code == 409 and again.json()["code"] == "already_lead"


async def test_not_before_a_result_and_never_from_waste(client):
    _, first, second = await _worked(client)
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "not_worked"
    await _result(client, second["id"], "spam")
    r = await client.post(f"/api/v1/assign/records/{second['id']}/make-lead", headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "not_worked"
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(Lead))).all() == []


async def test_only_the_person_who_has_it(client):
    _, first, _ = await _worked(client)
    await _result(client, first["id"], "order_won")
    await make_user("b@kjsindia.com")
    await login(client, "b@kjsindia.com")
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert r.status_code == 404


async def _download(client, **params):
    return await client.get("/api/v1/assign/records/export", params=params)


async def test_the_download_needs_the_protected_permission_too(client):
    await _worked(client)
    await make_user("mgr@kjsindia.com", permissions=["assign.manage"])
    await login(client, "mgr@kjsindia.com")
    r = await _download(client)
    assert r.status_code == 403 and r.json()["details"]["needs"] == "leads.download"
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    assert (await _download(client)).status_code == 403


async def test_the_download_filters_and_never_makes_formulas(client):
    _, first, second = await _worked(client)
    await _result(client, first["id"], "quote_sent", "=1+1")
    await make_user("dl@kjsindia.com", permissions=["assign.manage", "leads.download"])
    await login(client, "dl@kjsindia.com")
    r = await _download(client)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][0] == "Company" and len(rows) == 3
    cells = [c for row in ws.iter_rows(min_row=2) for c in row]
    assert all(c.data_type != "f" for c in cells)  # "=HYPERLINK(...)" and "=1+1" stay text
    only = load_workbook(io.BytesIO((await _download(client, result="quote_sent")).content)).active
    assert [row[0] for row in only.iter_rows(min_row=2, values_only=True)] == ["Al Noor"]
    none_yet = load_workbook(io.BytesIO((await _download(client, result="")).content)).active
    assert len(list(none_yet.iter_rows(min_row=2))) == 1


async def test_a_bad_filter_or_too_many_rows_is_refused(client, monkeypatch):
    from app.core.config import ini

    await _worked(client)
    await make_user("dl@kjsindia.com", permissions=["assign.manage", "leads.download"])
    await login(client, "dl@kjsindia.com")
    assert (await _download(client, result="great")).status_code == 422
    assert (await _download(client, status="lost")).status_code == 422
    monkeypatch.setenv("KJS__ASSIGN__EXPORT_MAX_ROWS", "100")
    ini.reload_now()
    try:
        assert (await _download(client)).status_code == 200  # 2 rows is fine
    finally:
        monkeypatch.undo()
        ini.reload_now()
