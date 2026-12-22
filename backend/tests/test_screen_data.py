"""Office TV screen, step 2: the numbers of the Today, Sales and Support pages (allowed, forbidden, empty, switched
off, cached, and counted right)."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.clock import local_day
from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.attendance import Attendance
from app.models.batch import BuyerRecord, RecordList
from app.models.breaks import Break
from app.models.lead import Lead
from app.models.ticket import Ticket
from app.models.user import User
from app.services import screen_data
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person

P = "/api/v1/screen"


@pytest.fixture(autouse=True)
def screen_on(monkeypatch):
    monkeypatch.setenv("KJS__MODULES__SCREEN", "on")
    for area in ("TICKETS", "ATTENDANCE", "SITE_INSIGHTS", "BATCHES", "BREAKS"):
        monkeypatch.setenv(f"KJS__MODULES__{area}", "on")
    ini.reload_now()
    screen_data.clear_cache()
    yield
    screen_data.clear_cache()
    for area in (
        "SCREEN",
        "TICKETS",
        "ATTENDANCE",
        "SITE_INSIGHTS",
        "BATCHES",
        "BREAKS",
        "MEETINGS",
        "MONITORING",
        "PEOPLE",
    ):
        monkeypatch.delenv(f"KJS__MODULES__{area}", raising=False)
    ini.reload_now()


async def _super(client):
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _add(*rows) -> None:
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


def _lead(**kw) -> Lead:
    return Lead(
        **{
            "source": "enquiry_form",
            "name": "Buyer",
            "consent": True,
            "consent_at": _now(),
            "country": "India",
        }
        | kw
    )


def _ticket(**kw) -> Ticket:
    base = {"title": "Secret printer problem", "description": "x", "status": "Open", "severity": "Medium"}
    return Ticket(**base | {"kind": "Incident", "project": "FACTORY_IT"} | kw)


def _off(monkeypatch, area: str) -> None:
    monkeypatch.setenv(f"KJS__MODULES__{area.upper()}", "off")
    ini.reload_now()
    screen_data.clear_cache()


# ---------- Who may ----------


@pytest.mark.parametrize("page", ["today", "sales", "support"])
async def test_logged_out_staff_and_admins_are_refused(client, page):
    assert (await client.get(f"{P}/{page}")).status_code == 401
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        r = await client.get(f"{P}/{page}")
        assert r.status_code == 401 and r.json()["code"] == "not_connected", (
            who
        )  # not the super admin: like no TV


async def test_screen_switched_off_hides_every_page(client, monkeypatch):
    await _super(client)
    _off(monkeypatch, "screen")
    for page in ("today", "sales", "support"):
        r = await client.get(f"{P}/{page}")
        assert r.status_code == 404 and r.json()["code"] == "module_off"


# ---------- An empty database: zeros, never sample numbers ----------


async def test_an_empty_day_gives_zeros(client):
    await _super(client)
    t = (await client.get(f"{P}/today")).json()
    assert t["leads"]["today"] == 0 and sum(t["leads"]["per_day"]) == 0 and len(t["leads"]["per_day"]) == 14
    assert t["tickets"]["open"] == 0 and t["tickets"]["reply_on_time"] is None  # nothing to count: a dash
    assert t["tasks"] == {"due_today": 0, "overdue": 0} and t["website"] == {"visitors_today": 0}
    assert t["people"]["staff"] == 1 and t["people"]["in"] == 0  # the super admin, not checked in
    s = (await client.get(f"{P}/sales")).json()
    assert s["month"]["count"] == 0 and s["won"]["count"] == 0 and s["sources"] == [] and s["countries"] == []
    assert s["waiting"] == {"count": 0, "oldest_minutes": None}
    u = (await client.get(f"{P}/support")).json()
    assert u["off"] is False and u["oldest"] is None and u["soon"]["count"] == 0
    assert u["reply_on_time"] is None and u["solved_on_time"] is None


# ---------- Parts switched off: their block is null, the Support page is skipped ----------


async def test_tickets_off_skips_support_and_the_ticket_tile(client, monkeypatch):
    await _super(client)
    _off(monkeypatch, "tickets")
    assert (await client.get(f"{P}/support")).json() == {"off": True}
    assert (await client.get(f"{P}/today")).json()["tickets"] is None


@pytest.mark.parametrize(
    "area,page,block",
    [
        ("attendance", "today", "people"),
        ("site_insights", "today", "website"),
        ("batches", "sales", "follow_ups"),
    ],
)
async def test_a_part_switched_off_gives_null(client, monkeypatch, area, page, block):
    await _super(client)
    if (
        area == "attendance"
    ):  # breaks, meetings, monitoring and people need attendance: off together, or the file is refused
        for other in ("breaks", "meetings", "monitoring", "people", "batches", "leave"):
            monkeypatch.setenv(f"KJS__MODULES__{other.upper()}", "off")
    _off(monkeypatch, area)
    assert getattr(ini.cfg().modules, area) == "off"  # really off (a broken rule would keep the old file)
    assert (await client.get(f"{P}/{page}")).json()[block] is None


# ---------- Counted right ----------


async def test_leads_today_this_month_funnel_sources_and_countries(client):
    await _super(client)
    now = _now()
    await _add(
        _lead(),
        _lead(source="koko", country="Germany", status="contacted", outcome="quote_sent"),
        _lead(country="Germany", status="closed", outcome="order_won", responded_at=now),
        _lead(created_at=now - timedelta(days=40), country="Spain"),  # last month, not in the week either
    )
    t = (await client.get(f"{P}/today")).json()
    assert t["leads"]["today"] == 3 and t["leads"]["per_day"][-1] == 3
    s = (await client.get(f"{P}/sales")).json()
    assert s["month"]["count"] == 3 and s["month"]["running"][-1] == 3 and s["month"]["target"] == 250
    assert [f["count"] for f in s["funnel"]] == [3, 2, 2, 1]
    assert s["won"] == {"count": 1, "target": None}  # 0 = no goal line
    assert s["countries"][0] == {"name": "Germany", "count": 2}
    assert {x["name"] for x in s["sources"]} == {"enquiry_form", "koko"}
    assert s["waiting"]["count"] == 2  # new and nobody answered: today's and the 40-day-old one


async def test_follow_ups_due_today_and_missed(client):
    await _super(client)
    today = local_day(_now())
    async with AsyncSessionLocal() as db:
        lst = RecordList(name="Coffee buyers")
        db.add(lst)
        await db.commit()
    rec = {"status": "call_back", "company": "Buyer Ltd", "category": "coffee", "list_id": lst.id}
    await _add(
        BuyerRecord(**rec, call_back_on=today),
        BuyerRecord(**rec, call_back_on=today - timedelta(days=2)),
        BuyerRecord(
            **rec | {"status": "done"}, call_back_on=today - timedelta(days=2)
        ),  # done: not a follow-up
    )
    assert (await client.get(f"{P}/sales")).json()["follow_ups"] == {"due_today": 1, "missed": 1}


async def test_tickets_late_soon_closed_and_oldest_without_titles(client):
    await _super(client)
    now = _now()
    await _add(
        _ticket(severity="Critical", created_at=now - timedelta(hours=5)),  # 4 h to solve: late
        _ticket(severity="Critical", created_at=now - timedelta(hours=3)),  # due in 1 h: about to miss
        _ticket(status="Resolved", done_at=now, created_at=now - timedelta(hours=1)),  # closed today, in time
        _ticket(deleted_at=now, created_at=now - timedelta(days=30)),  # deleted: never counted
    )
    r = await client.get(f"{P}/support")
    u = r.json()
    assert u["tickets"]["open"] == 2 and u["tickets"]["late"] == 1 and u["tickets"]["closed_today"] == 1
    assert u["soon"]["count"] == 1 and u["soon"]["next"].startswith("KJS-") and 0 < u["soon"]["minutes"] <= 60
    assert u["oldest"]["days"] == 0
    assert [x["count"] for x in u["by_severity"] if x["name"] == "Critical"] == [2]
    assert u["solved_on_time"] == 100 and sum(u["opened"]) == 3 and sum(u["closed"]) == 1
    assert "Secret printer" not in r.text  # the TV is public: numbers, never titles


async def test_on_hold_time_is_not_counted_as_late(client):
    await _super(client)
    now = _now()
    await _add(
        _ticket(
            status="On hold",
            severity="Critical",
            created_at=now - timedelta(hours=5),
            sla_paused_at=now - timedelta(hours=4),
        )
    )
    assert (await client.get(f"{P}/support")).json()["tickets"]["late"] == 0


async def test_reply_on_time_counts_only_tickets_whose_time_is_up(client):
    await _super(client)
    now = _now()
    await _add(
        _ticket(
            severity="Critical",
            created_at=now - timedelta(hours=2),
            first_response_at=now - timedelta(hours=1),
        ),
        _ticket(severity="Critical", created_at=now - timedelta(hours=2)),  # no reply, 30 min was up: missed
        _ticket(severity="Low", created_at=now - timedelta(minutes=5)),  # 9 h to reply: not counted yet
    )
    assert (await client.get(f"{P}/support")).json()["reply_on_time"] == 0
    await _add(
        _ticket(
            severity="Critical",
            created_at=now - timedelta(hours=1),
            first_response_at=now - timedelta(minutes=50),
        )
    )
    screen_data.clear_cache()
    assert (await client.get(f"{P}/support")).json()["reply_on_time"] == 33  # 1 of 3


# ---------- Kept for cache_seconds; a saved setting shows at once ----------


async def test_answers_are_kept_and_a_save_clears_them(client):
    await _super(client)
    assert (await client.get(f"{P}/today")).json()["leads"]["today"] == 0
    await _add(_lead())
    assert (await client.get(f"{P}/today")).json()["leads"]["today"] == 0  # kept: one read for many TVs
    s = (await client.get(f"{P}/settings")).json()
    s["targets"]["leads_month"] = 400
    assert (await client.put(f"{P}/settings", json=s, headers=HDR)).status_code == 200
    assert (await client.get(f"{P}/sales")).json()["month"]["target"] == 400
    assert (await client.get(f"{P}/today")).json()["leads"]["today"] == 1


async def test_a_forgotten_break_from_days_ago_is_not_on_a_break_now(client):
    await _super(client)
    now = _now()
    async with AsyncSessionLocal() as db:
        me = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
        other = User(name="b", email="b@kjsindia.com", firebase_uid="b-uid", status="active", permissions=[])
        db.add(other)
        await db.flush()
        days = []
        for who, ago in ((me.id, timedelta(minutes=20)), (other.id, timedelta(days=3))):
            a = Attendance(user_id=who, day=local_day(now - ago), check_in_at=now - ago - timedelta(hours=1))
            db.add(a)
            await db.flush()
            days.append(Break(user_id=who, attendance_id=a.id, started_at=now - ago))
        db.add_all(days)
        await db.commit()
    p = (await client.get(f"{P}/today")).json()["people"]
    assert p["on_break"] == 1 and 19 <= p["longest_break_minutes"] <= 21


async def test_a_new_target_shows_at_once_even_where_the_counts_are_kept(client, monkeypatch):
    """Another server process keeps its own counts and never hears of the save: the target must still be new."""
    await _super(client)
    assert (await client.get(f"{P}/sales")).json()["month"]["target"] == 250
    monkeypatch.setattr(screen_data, "clear_cache", lambda: None)  # as if the save ran in another process
    s = (await client.get(f"{P}/settings")).json()
    s["targets"] |= {"leads_month": 0, "orders_month": 12}
    assert (await client.put(f"{P}/settings", json=s, headers=HDR)).status_code == 200
    out = (await client.get(f"{P}/sales")).json()
    assert out["month"]["target"] is None and out["won"]["target"] == 12
