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
        f"/api/v1/assign/records/{rec_id}",
        json={"status": "done", "outcome": note, "result": result},
        headers=HDR,
    )


async def test_a_worked_record_becomes_my_lead_once(client):
    uid, first, _ = await _worked(client)
    await _result(client, first["id"], "quote_sent", "Wants 2 tonnes")
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert r.status_code == 201
    async with AsyncSessionLocal() as db:
        lead = await db.get(Lead, r.json()["lead_id"])
        rec = await db.get(BuyerRecord, first["id"])
    assert (
        lead.assigned_to == uid
        and lead.source == "internal"
        and lead.name == "Omar"
        and lead.company == "Al Noor"
    )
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


async def _xlsx(**filters):
    from app.services import record_export_service

    full = {k: None for k in ("result", "status", "category", "user_id", "list_id", "done_from", "done_to")}
    async with AsyncSessionLocal() as db:
        return load_workbook(io.BytesIO(await record_export_service.excel(db, **(full | filters)))).active


async def test_the_download_is_not_open_yet_it_comes_with_the_pin():
    from app.main import app

    assert not [r for r in app.routes if "export" in getattr(r, "path", "") and "/assign/" in r.path]


async def test_the_excel_filters_and_never_makes_formulas_or_fails_on_odd_characters(client):
    _, first, second = await _worked(client)
    await _result(client, first["id"], "quote_sent", "=1+1\x0bodd")
    ws = await _xlsx()
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][0] == "Company" and len(rows) == 3
    assert all(
        c.data_type != "f" for row in ws.iter_rows(min_row=2) for c in row
    )  # "=HYPERLINK(...)" stays text
    assert [row[0] for row in (await _xlsx(result="quote_sent")).iter_rows(min_row=2, values_only=True)] == [
        "Al Noor"
    ]
    assert len(list((await _xlsx(result="")).iter_rows(min_row=2))) == 1


async def test_a_bad_filter_or_too_many_rows_is_refused(client, monkeypatch):
    from app.core.config import ini
    from app.core.errors import AppError

    await _worked(client)
    for bad in ({"result": "great"}, {"status": "lost"}):
        try:
            await _xlsx(**bad)
            raise AssertionError(bad)
        except AppError as e:
            assert e.status_code == 422
    monkeypatch.setenv("KJS__ASSIGN__EXPORT_MAX_ROWS", "100")
    ini.reload_now()
    try:
        assert len(list((await _xlsx()).iter_rows(min_row=2))) == 2
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_no_reply_is_never_made_a_lead(client, monkeypatch):
    from app.core.config import ini

    monkeypatch.setenv("KJS__ASSIGN__NO_REPLY_TRIES", "1")  # the first no reply closes it (done, no_reply)
    ini.reload_now()
    try:
        _, first, _ = await _worked(client)
        await _result(client, first["id"], "no_reply")
        r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
        assert r.status_code == 409 and r.json()["code"] == "not_worked"
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_a_long_phone_is_refused_never_cut(client):
    _, first, _ = await _worked(client)
    await _result(client, first["id"], "order_won")
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
        rec.phone = "+971 50 123 4567 / +971 4 123 4567"
        await db.commit()
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert (
        r.status_code == 422 and r.json()["code"] == "lead_form" and "phone" in r.json()["details"]["fields"]
    )


async def test_a_finished_batch_still_lists_its_records_for_make_a_lead(client):
    _, first, second = await _worked(client)
    await _result(client, first["id"], "order_won")
    r = await _result(client, second["id"], "spam")
    assert r.json()["batch_status"] == "done"
    (batch,) = (await client.get("/api/v1/assign/my-batches")).json()
    assert batch["status"] == "done" and {x["id"] for x in batch["records"]} == {first["id"], second["id"]}
    made = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert made.status_code == 201


async def test_bad_details_are_refused_like_on_the_lead_form(client):
    _, first, _ = await _worked(client)
    await _result(client, first["id"], "order_won")
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
        rec.email = "n/a"  # phone stays valid: the email is what fails
        await db.commit()
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert (
        r.status_code == 422 and r.json()["code"] == "lead_form" and "email" in r.json()["details"]["fields"]
    )
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
        rec.email, rec.phone = "omar@alnoor.ae", "  "
        await db.commit()
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "no_contact"
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(Lead))).all() == []


async def test_a_lead_record_cant_be_undone_or_sent_back(client):
    _, first, _ = await _worked(client)
    await _result(client, first["id"], "quote_sent")
    await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    url = f"/api/v1/assign/records/{first['id']}"
    for body in (
        {"status": "assigned", "outcome": ""},
        {"status": "done", "outcome": "", "result": "no_reply"},
        {"status": "done", "outcome": "", "result": "spam"},
    ):
        r = await client.patch(url, json=body, headers=HDR)
        assert r.status_code == 409 and r.json()["code"] == "already_lead", body
    ok = await client.patch(
        url, json={"status": "done", "outcome": "Sent price list", "result": "quote_sent"}, headers=HDR
    )
    assert ok.status_code == 200  # the note can still change


async def test_a_call_back_made_a_lead_leaves_the_call_back_flow(client):
    from datetime import timedelta

    from tests.test_call_back import _noon, _work

    _, first, _ = await _worked(client)
    day = _work(1)
    await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "done", "outcome": "", "result": "call_back", "call_back_on": str(day)},
        headers=HDR,
    )
    made = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert made.status_code == 201
    async with AsyncSessionLocal() as db:
        assert f"Call back on {day:%d %b %Y}" in (await db.get(Lead, made.json()["lead_id"])).message
    async with AsyncSessionLocal() as db:
        await assign_service.take_back(db, _noon(day))
        await db.commit()
        await assign_service.take_back(db, _noon(day + timedelta(days=30)))
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert rec.status == "done" and rec.call_back_on is None and rec.lead_id is not None


async def test_a_call_back_lead_keeps_its_place_on_any_save(client):
    from tests.test_call_back import _work

    _, first, _ = await _worked(client)
    url = f"/api/v1/assign/records/{first['id']}"
    await client.patch(
        url,
        json={"status": "done", "outcome": "", "result": "call_back", "call_back_on": str(_work(1))},
        headers=HDR,
    )
    await client.post(f"{url}/make-lead", headers=HDR)
    # What the card sends for a note: the result it shows (call back) and a day
    r = await client.patch(
        url,
        json={"status": "done", "outcome": "Emailed", "result": "call_back", "call_back_on": str(_work(2))},
        headers=HDR,
    )
    assert r.status_code == 200
    r = await client.patch(url, json={"status": "done", "outcome": "Emailed again"}, headers=HDR)
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
    assert (
        rec.status == "done"
        and rec.result == "call_back"
        and rec.call_back_on is None
        and rec.outcome == "Emailed again"
    )


async def test_a_lead_note_saves_without_a_day(client):
    from tests.test_call_back import _work

    _, first, _ = await _worked(client)
    url = f"/api/v1/assign/records/{first['id']}"
    await client.patch(
        url,
        json={"status": "done", "outcome": "", "result": "call_back", "call_back_on": str(_work(1))},
        headers=HDR,
    )
    await client.post(f"{url}/make-lead", headers=HDR)
    r = await client.patch(url, json={"status": "done", "outcome": "Price sent"}, headers=HDR)
    assert r.status_code == 200 and r.json()["record"]["outcome"] == "Price sent"


async def test_a_blank_contact_name_falls_back_to_the_company(client):
    _, first, _ = await _worked(client)
    await _result(client, first["id"], "order_won")
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
        rec.contact_name = "   "
        await db.commit()
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    async with AsyncSessionLocal() as db:
        assert (await db.get(Lead, r.json()["lead_id"])).name == "Al Noor"


async def test_no_second_lead_for_a_buyer_already_a_lead(client):
    from datetime import datetime, timezone

    _, first, _ = await _worked(client)
    await _result(client, first["id"], "quote_sent")
    async with AsyncSessionLocal() as db:  # someone typed Omar in already, phone written another way
        db.add(
            Lead(
                name="Omar K",
                email="",
                phone="00971 50 123 4567",
                source="internal",
                status="contacted",
                consent=True,
                consent_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
        existing = await db.scalar(select(Lead.id).where(Lead.name == "Omar K"))
    r = await client.post(f"/api/v1/assign/records/{first['id']}/make-lead", headers=HDR)
    assert (
        r.status_code == 409
        and r.json()["code"] == "lead_exists"
        and r.json()["details"]["lead_id"] == existing
    )


async def test_a_big_excel_is_quick():
    import time

    from app.services import record_export_service

    t = time.monotonic()
    record_export_service._book([["Al Noor", "=1+1"] + ["x"] * 13 for _ in range(20000)])
    assert time.monotonic() - t < 60  # was minutes (every row re-read the whole sheet)
