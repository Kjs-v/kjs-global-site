"""Holidays from an Excel / CSV file: who may, what each row says, and that saving is all or none."""

import asyncio
import io
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.models.audit import AuditLog
from app.models.calendar import Holiday
from app.models.leave import LeaveRequest
from app.services import calendar_service, holiday_import
from tests.conftest import HDR, signed_in
from tests.test_half_day import D, _day, _leave, _people

URL = "/api/v1/admin/holidays/import"


def xlsx(*rows) -> bytes:
    book, out = Workbook(), io.BytesIO()
    for r in rows:
        book.active.append(r)
    book.save(out)
    return out.getvalue()


async def _preview(client, name: str, data: bytes):
    return await client.post(f"{URL}/preview", headers=HDR, files={"file": (name, data)})


async def _count() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(Holiday))


# ---------- Who ----------
async def test_employee_may_not_upload(client):
    await signed_in(client, "e@kjsindia.com")
    assert (await _preview(client, "h.csv", b"Date,Name\n01/01/2027,New Year\n")).status_code == 403
    body = {"holidays": [{"day": "2027-01-01", "name": "New Year"}]}
    assert (await client.post(URL, headers=HDR, json=body)).status_code == 403
    assert await _count() == 0


async def test_excel_preview_then_save(client):
    await signed_in(client, "hr@kjsindia.com", permissions=["calendar.edit"])
    data = xlsx(
        ["Holiday list 2027"],
        ["S.No", "Date", "Day", "Occasion"],
        [1, datetime(2027, 1, 1), "Friday", "New Year"],
        [2, "26/01/2027", "Tuesday", "Republic Day"],
    )
    r = await _preview(client, "Holidays.XLSX", data)
    assert r.status_code == 200, r.text
    assert [(x["day"], x["name"], x["skip"]) for x in r.json()] == [
        ("2027-01-01", "New Year", ""),
        ("2027-01-26", "Republic Day", ""),
    ]
    assert await _count() == 0  # a preview saves nothing
    body = {"holidays": [{"day": x["day"], "name": x["name"]} for x in r.json()]}
    r = await client.post(URL, headers=HDR, json=body)
    assert (r.status_code, r.json()) == (201, {"added": 2, "skipped": 0})
    async with AsyncSessionLocal() as db:
        q = select(func.count()).select_from(AuditLog).where(AuditLog.action == "holiday.added")
        assert await db.scalar(q) == 2
    r = await client.post(URL, headers=HDR, json=body)  # the same file again
    assert r.json() == {"added": 0, "skipped": 2} and await _count() == 2


# ---------- Each row ----------
async def test_every_kind_of_row(client):
    await signed_in(client, "admin@kjsindia.com", role="admin")
    await client.post("/api/v1/admin/holidays", headers=HDR, json={"day": "2026-12-25", "name": "Christmas"})
    csv = (
        "Date;Name\n01/01/2099;New Year\n02/10/2020;Gandhi Jayanti\n25/12/2026;Xmas\n32/01/2099;Bad\n"
        f";No date\n03/01/2099;\n04/01/2099;x\n05/01/2099;{'y' * 101}\n\n01.01.2099;Again\n"
    )
    rows = (await _preview(client, "h.csv", csv.encode())).json()  # ";" = Excel's CSV in many countries
    assert [(r["skip"], r["past"]) for r in rows[:2]] == [("", False), ("", True)]
    assert [r["skip"] for r in rows[2:]] == [
        "Already added",
        "Not a real date",
        "Date is missing",
        "Name is missing",
        "Name must be 2 to 100 letters",
        "Name must be 2 to 100 letters",
        "Same date twice in this file",
    ]


@pytest.mark.parametrize(
    "text",
    ["05/06/2026", "5-6-26", "05.06.2026", "5 Jun 2026", "5th June 2026", "Fri, 5 Jun 2026", "Friday 05-06-2026",
     "June 5, 2026", "2026-06-05", "2026-06-05 00:00:00", "5-Jun-26"],
)  # fmt: skip
def test_dates_are_read_day_first(text):
    assert holiday_import.read_day(text) == date(2026, 6, 5)


@pytest.mark.parametrize("text", ["", "31/02/2027", "06/25/2026", "soon", "2027", "46023", "Friday"])
def test_not_a_date(text):
    assert holiday_import.read_day(text) is None


# ---------- Bad files ----------
@pytest.mark.parametrize(
    "name, data, status, code",
    [
        ("h.pdf", b"%PDF-1.4 %%EOF", 422, "file_type"),
        ("h.xls", b"old", 422, "file_type"),
        ("h.xlsx", b"not excel", 422, "file_broken"),
        ("h.csv", b"", 422, "file_broken"),
        ("h.csv", b"Company,Phone\nA,1\n", 422, "bad_file"),
        ("h.csv", b"Date,Name\n", 422, "empty"),
        ("h.csv", b"a" * (2 * 1024 * 1024 + 1), 413, "too_big"),
    ],
    ids=["pdf", "old excel", "damaged", "nothing", "other columns", "no rows", "too big"],
)
async def test_bad_files(client, name, data, status, code):
    await signed_in(client, "admin@kjsindia.com", role="admin")
    r = await _preview(client, name, data)
    assert (r.status_code, r.json()["code"]) == (status, code)


async def test_too_many_rows(client, monkeypatch):
    monkeypatch.setenv("KJS__HOLIDAYS__IMPORT_MAX_ROWS", "10")
    ini.reload_now()
    await signed_in(client, "admin@kjsindia.com", role="admin")
    lines = [f"{d:02}/01/2099,Day {d}" for d in range(1, 12)]
    ok = await _preview(client, "h.csv", "\n".join(["Date,Name", *lines[:10]]).encode())
    assert ok.status_code == 200 and len(ok.json()) == 10
    r = await _preview(client, "h.csv", "\n".join(["Date,Name", *lines]).encode())
    assert r.json()["code"] == "too_many_rows"
    rows = [{"day": f"2099-01-{d:02}", "name": "Day"} for d in range(1, 12)]
    assert (await client.post(URL, headers=HDR, json={"holidays": rows})).status_code == 422
    assert (await client.post(URL, headers=HDR, json={"holidays": []})).status_code == 422


# ---------- Leave, and all or none ----------
async def test_leave_is_given_back_as_when_added_by_hand():
    me, boss = await _people()
    await _leave(me, boss, half=False)
    assert await _day(me) == ("leave", 0, 1, 0)
    async with AsyncSessionLocal() as db:
        rows = [(date(2027, 1, 1), "New Year"), (D, "Festival")]
        assert await holiday_import.save(db, await db.merge(boss), rows) == {"added": 2, "skipped": 0}
    assert await _day(me) == ("holiday", 0, 0, 0)


async def test_a_failure_midway_saves_nothing(monkeypatch):
    me, boss = await _people()
    await _leave(me, boss, half=False)
    real = calendar_service.put_holiday

    async def fails_on_new_year(db, actor, day, name):
        if day == date(2027, 1, 1):
            raise RuntimeError("database went away")
        return await real(db, actor, day, name)

    monkeypatch.setattr(calendar_service, "put_holiday", fails_on_new_year)
    async with AsyncSessionLocal() as db:
        with pytest.raises(RuntimeError):
            await holiday_import.save(
                db, await db.merge(boss), [(D, "Festival"), (date(2027, 1, 1), "New Year")]
            )
    assert await _count() == 0 and await _day(me) == ("leave", 0, 1, 0)


async def test_same_date_added_by_someone_else_in_that_moment(monkeypatch):
    me, boss = await _people()
    async with AsyncSessionLocal() as db:
        await calendar_service.add_holiday(db, await db.merge(boss), D, "Festival")

    async def saw_nothing(db, days):
        return set()

    monkeypatch.setattr(holiday_import, "_taken", saw_nothing)
    async with AsyncSessionLocal() as db:
        with pytest.raises(AppError) as e:
            await holiday_import.save(
                db, await db.merge(boss), [(date(2026, 10, 1), "Earlier"), (D, "Festival")]
            )
    assert e.value.status_code == 409 and await _count() == 1


async def test_leave_is_locked_before_the_first_holiday_is_added(monkeypatch):
    """A leave being cancelled right now: the upload waits for it before it touches anything (no deadlock)."""
    me, boss = await _people()
    await _leave(me, boss, half=False)
    real, put = calendar_service.put_holiday, []

    async def noted(db, actor, day, name):
        put.append(day)
        return await real(db, actor, day, name)

    monkeypatch.setattr(calendar_service, "put_holiday", noted)

    async def upload():
        async with AsyncSessionLocal() as db:
            rows = [(D - timedelta(days=1), "Before the leave"), (D, "Festival")]
            return await holiday_import.save(db, await db.merge(boss), rows)

    async with AsyncSessionLocal() as cancelling:
        await cancelling.execute(select(LeaveRequest).with_for_update())
        task = asyncio.create_task(upload())
        await asyncio.sleep(1)
        assert put == [] and not task.done()
        await cancelling.rollback()
    assert (await asyncio.wait_for(task, 10))["added"] == 2 and len(put) == 2


# ---------- The file on its way in ----------
@pytest.mark.parametrize("sep", [",", ";", "\t"])
@pytest.mark.parametrize("title", ["", "KJS holiday list\n", "KJS, holiday list 2027\n\n"])
def test_csv_with_a_title_line_and_any_separator(sep, title):
    text = f"{title}Date{sep}Name\n01/01/2027{sep}New Year\n"
    assert holiday_import.read_rows("h.csv", text.encode()) == [("01/01/2027", "New Year")]


def test_nginx_lets_the_biggest_allowed_file_through():
    conf = (Path(__file__).parents[2] / "deploy/nginx/default.conf").read_text(encoding="utf-8")
    block = conf.split("location = /api/v1/admin/holidays/import/preview {")[1].split("}")[0]
    assert "client_max_body_size 11m;" in block  # holidays.ini import_max_mb may be 10 at most
