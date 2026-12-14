"""Plan C, step 1: one outcome list on the server, results on imported records, import skips what is a lead."""

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.batch import BuyerRecord
from app.services import assign_service
from tests.conftest import HDR, login, make_user
from tests.test_job_fixes import _at, _setup, take_back_3  # noqa: F401 (fixture)


async def test_everyone_logged_in_reads_the_one_list(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    rows = (await client.get("/api/v1/employee/outcomes")).json()
    keys = {r["key"]: r["kind"] for r in rows}
    assert keys["spam"] == "waste" and keys["wrong_number"] == "waste" and keys["call_back"] == "worked"


async def test_logged_out_cant_read_it(client):
    assert (await client.get("/api/v1/employee/outcomes")).status_code == 401


async def test_a_record_result_must_be_from_the_list(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    rec = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"][0]
    url = f"/api/v1/assign/records/{rec['id']}"
    bad = await client.patch(url, json={"status": "done", "outcome": "x", "result": "great"}, headers=HDR)
    assert bad.status_code == 422 and bad.json()["code"] == "bad_result"
    ok = await client.patch(
        url, json={"status": "skipped", "outcome": "Fake firm", "result": "spam"}, headers=HDR
    )
    assert ok.status_code == 200 and ok.json()["record"]["result"] == "spam"
    assert ok.json()["record"]["outcome"] == "Fake firm"  # the note stays apart


async def test_import_skips_rows_that_are_already_leads(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                name="Omar",
                email="Omar@AlNoor.ae",
                phone="",
                source="enquiry_form",
                status="new",
                consent=True,
                consent_at=now,
            )
        )
        db.add(
            Lead(
                name="Ada",
                email="",
                phone="+234 801 234 5678",
                source="koko",
                status="new",
                consent=True,
                consent_at=now,
            )
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = (
        "Company,Email,Phone,Category\n"
        "Al Noor,omar@alnoor.ae,,coffee\n"  # same email as a lead (any case)
        "Lagos Foods,,2348012345678,coffee\n"  # same phone digits as a lead
        "Cairo Beans,new@cb.eg,,coffee\n"  # new
    )
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    body = r.json()
    assert r.status_code == 201 and body["added"] == 1
    assert [s["reason"] for s in body["skipped"]] == ["already in the system", "already in the system"]
    async with AsyncSessionLocal() as db:
        assert [x.company for x in (await db.scalars(select(BuyerRecord))).all()] == ["Cairo Beans"]


async def test_a_waste_result_finishes_the_record_and_never_comes_back(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, second = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    r = await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "assigned", "outcome": "", "result": "spam"},
        headers=HDR,
    )
    assert r.json()["record"]["status"] == "skipped"  # finished: it never keeps the batch open
    async with AsyncSessionLocal() as db:
        await assign_service.return_open_batch(db, a)  # e.g. the person leaves
        await db.commit()
        spam = await db.get(BuyerRecord, first["id"])
        other = await db.get(BuyerRecord, second["id"])
    assert spam.status == "skipped" and other.status == "new"


async def test_import_knows_a_lead_phone_with_or_without_the_country_code(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                name="Ravi",
                phone="+91 98765 43210",
                source="koko",
                status="new",
                consent=True,
                consent_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = "Company,Phone,Category\nAcme,+91 (0) 98765 43210,coffee\n"
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.json()["added"] == 0 and r.json()["skipped"][0]["reason"] == "already in the system"


async def test_a_final_result_finishes_the_record_even_when_sent_without_it_later(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    url = f"/api/v1/assign/records/{first['id']}"
    r = await client.patch(
        url, json={"status": "assigned", "outcome": "", "result": "quote_sent"}, headers=HDR
    )
    assert r.json()["record"]["status"] == "done"
    r = await client.patch(url, json={"status": "skipped", "outcome": "", "result": "spam"}, headers=HDR)
    r = await client.patch(
        url, json={"status": "assigned", "outcome": "again"}, headers=HDR
    )  # reopened, no result
    assert (
        r.json()["record"]["status"] == "assigned" and r.json()["record"]["result"] == ""
    )  # never assigned + spam


async def test_another_country_code_is_another_person(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                name="Ravi",
                phone="+91 98765 43210",
                source="koko",
                status="new",
                consent=True,
                consent_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = "Company,Phone,Category\nNY Beans,+1 98765 43210,coffee\nLocal Co,098765 43210,coffee\n"
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.json()["added"] == 1  # +1 is someone else; the local number is the lead
    assert r.json()["skipped"][0]["row"] == 3


async def test_a_call_back_that_goes_back_to_the_pool_starts_clean(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "assigned", "outcome": "Ring Friday"},
        headers=HDR,
    )
    async with AsyncSessionLocal() as db:
        await assign_service.return_open_batch(db, a)
        await db.commit()
        rec = await db.get(BuyerRecord, first["id"])
    assert (
        rec.status == "new"
        and rec.result == ""
        and rec.outcome == ""
        and "Earlier note: Ring Friday" in rec.notes
    )


async def test_the_status_follows_the_result(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, second = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    r = await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "done", "outcome": "", "result": "spam"},
        headers=HDR,
    )
    assert r.json()["record"]["status"] == "skipped"
    r = await client.patch(
        f"/api/v1/assign/records/{second['id']}",
        json={"status": "skipped", "outcome": "", "result": "quote_sent"},
        headers=HDR,
    )
    assert r.json()["record"]["status"] == "done" and r.json()["batch_status"] == "done"


async def test_import_knows_a_lead_saved_without_a_country_code(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                name="Ravi",
                phone="98765 43210",
                source="koko",
                status="new",
                consent=True,
                consent_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = "Company,Phone,Category\nAcme,+91 98765 43210,coffee\n"
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.json()["added"] == 0 and r.json()["skipped"][0]["reason"] == "already in the system"


async def test_a_status_change_without_a_result_never_leaves_them_disagreeing(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    url = f"/api/v1/assign/records/{first['id']}"
    await client.patch(url, json={"status": "skipped", "outcome": "", "result": "spam"}, headers=HDR)
    r = await client.patch(url, json={"status": "done", "outcome": "turned out real"}, headers=HDR)
    assert r.json()["record"]["status"] == "done" and r.json()["record"]["result"] == ""


async def test_a_lead_closed_as_spam_never_blocks_the_real_buyer(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                name="x",
                email="buy@real.com",
                source="enquiry_form",
                status="closed",
                outcome="spam",
                consent=True,
                consent_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = "Company,Email,Category\nReal Co,buy@real.com,coffee\n"
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.json()["added"] == 1


async def test_no_reply_sends_it_back_for_someone_else_to_try(client):
    (a,) = await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    r = await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "assigned", "outcome": "rang twice", "result": "no_reply"},
        headers=HDR,
    )
    assert r.status_code == 200
    async with AsyncSessionLocal() as db:
        rec = await db.get(BuyerRecord, first["id"])
    assert rec.status == "new" and rec.batch_id is None and rec.returned_from == a
    assert "Earlier: no reply" in rec.notes and "rang twice" in rec.notes


async def test_import_knows_a_phone_written_with_00(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                name="Ravi",
                phone="+91 98765 43210",
                source="koko",
                status="new",
                consent=True,
                consent_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = "Company,Phone,Category\nAcme,0091 98765 43210,coffee\n"
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.json()["added"] == 0


async def test_no_reply_stops_going_round_after_the_set_tries(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    async with AsyncSessionLocal() as db:
        (await db.get(BuyerRecord, first["id"])).no_reply_count = 2  # two others had no reply already
        await db.commit()
    r = await client.patch(
        f"/api/v1/assign/records/{first['id']}",
        json={"status": "assigned", "outcome": "", "result": "no_reply"},
        headers=HDR,
    )
    rec = r.json()["record"]
    assert rec["status"] == "done" and rec["result"] == "no_reply"  # the third: closed, not given out again


def test_same_phone_rules():
    from app.services.assign_service import _same_phone as same

    lead = ("+91 98765 43210", "India")
    for row in [
        ("098765 43210", ""),
        ("0091 98765 43210", ""),
        ("+91 (0) 98765 43210", "IN"),
        ("98765 43210", "IN"),
    ]:
        assert same(*row, *lead), row
    assert not same("+1 98765 43210", "USA", *lead)  # both with a code: two people
    assert same("07911 123456", "UK", "+44 7911 123456", "UK")  # a local number and the full one
    assert not same("123", "", "123", "")
    assert same("+380 67 123 4567", "", "+380 67 123 4567", "")  # a 0 inside the country code stays
    assert same("+33 (0)6 12 34 56 78", "", "+33 6 12 34 56 78", "")


async def test_another_email_on_the_same_line_is_another_person(client):
    from datetime import datetime, timezone

    from app.models.lead import Lead

    async with AsyncSessionLocal() as db:
        db.add(
            Lead(
                name="b1",
                email="buyer1@acme.com",
                phone="+91 40 1111 1111",
                source="koko",
                status="new",
                consent=True,
                consent_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    await make_user("boss@kjsindia.com", permissions=["leads.view", "assign.manage"])
    await login(client, "boss@kjsindia.com")
    csv = "Company,Email,Phone,Category\nAcme,buyer2@acme.com,040-1111-1111,coffee\n"
    r = await client.post(
        "/api/v1/assign/import", files={"file": ("b.csv", csv.encode(), "text/csv")}, headers=HDR
    )
    assert r.json()["added"] == 1


async def test_a_record_closed_after_its_last_no_reply_cant_be_reopened(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    async with AsyncSessionLocal() as db:
        (await db.get(BuyerRecord, first["id"])).no_reply_count = 2
        await db.commit()
    url = f"/api/v1/assign/records/{first['id']}"
    await client.patch(url, json={"status": "assigned", "outcome": "", "result": "no_reply"}, headers=HDR)
    r = await client.patch(url, json={"status": "assigned", "outcome": "try again"}, headers=HDR)
    assert r.status_code == 409 and r.json()["code"] == "no_reply_closed"


async def test_a_closed_no_reply_keeps_its_note_editable_but_not_reopenable(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    first, _ = (await client.get("/api/v1/assign/my-batches")).json()[0]["records"]
    async with AsyncSessionLocal() as db:
        (await db.get(BuyerRecord, first["id"])).no_reply_count = 2
        await db.commit()
    url = f"/api/v1/assign/records/{first['id']}"
    await client.patch(url, json={"status": "assigned", "outcome": "", "result": "no_reply"}, headers=HDR)
    note = await client.patch(url, json={"status": "done", "outcome": "left voicemail"}, headers=HDR)
    assert note.status_code == 200 and note.json()["record"]["outcome"] == "left voicemail"
    sneaky = await client.patch(url, json={"status": "assigned", "outcome": "", "result": ""}, headers=HDR)
    assert sneaky.status_code == 409
    two_step = await client.patch(url, json={"status": "done", "outcome": "x", "result": ""}, headers=HDR)
    assert two_step.status_code == 409  # its result can't be wiped first either


async def test_records_past_a_lowered_try_limit_are_closed_not_hidden(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        for rec in (await db.scalars(select(BuyerRecord))).all():
            rec.no_reply_count = 5  # more than the limit (3)
        await db.commit()
        await assign_service.run(db)
        recs = (await db.scalars(select(BuyerRecord))).all()
    assert {(x.status, x.result) for x in recs} == {("done", "no_reply")}


async def test_no_reply_calls_still_count_on_the_batch(client):
    await _setup(client, "a@kjsindia.com")
    async with AsyncSessionLocal() as db:
        await assign_service.run(db)
    await login(client, "a@kjsindia.com")
    batch = (await client.get("/api/v1/assign/my-batches")).json()[0]
    for rec in batch["records"]:
        await client.patch(
            f"/api/v1/assign/records/{rec['id']}",
            json={"status": "assigned", "outcome": "", "result": "no_reply"},
            headers=HDR,
        )
    after = (await client.get("/api/v1/assign/my-batches")).json()[0]
    assert after["status"] == "done" and after["size"] == 2 and after["done"] == 2  # 2 of 2, not 0 of 0
