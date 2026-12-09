"""app/clean_autotest.py: all leads and the AUTOTEST rows and people go; real employees, products and admins stay."""

from datetime import datetime, timezone

from sqlalchemy import select, text

from app import clean_autotest as clean
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.catalog import Category, Product
from app.models.file import StoredFile
from app.models.hero import HeroStat
from app.models.lead import Lead, LeadNote
from app.models.notification import Notification
from app.models.task import Task
from app.models.user import User
from tests.conftest import make_user, uid_of

QUIET = {"out": lambda *_: None}
MINE = ["real-coffee", "autotest-best-1", "autotest-best-2", "real-in-mixed"]
MINE_CATS = ["t-coffee", "autotest-cat", "autotest-mixed"]
MINE_SQL = "slug IN (" + ", ".join(f"'{s}'" for s in MINE) + ")"


async def _count(table: str, where: str = "true") -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(text(f"SELECT count(*) FROM {table} WHERE {where}"))


async def _user(email_or_id) -> User | None:
    async with AsyncSessionLocal() as db:
        if isinstance(email_or_id, int):
            return await db.get(User, email_or_id)
        return await db.scalar(select(User).where(User.email == email_or_id))


async def _setup() -> int:
    """A real catalogue and staff with test rows mixed in. Returns the id of the test admin ("ZAP")."""
    await make_user("admin@kjsindia.com", role="admin")
    await make_user("zap@kjsindia.com", role="admin")
    await make_user("real@kjsindia.com")
    await make_user("autotest.staff1@kjsindia.com")
    async with AsyncSessionLocal() as db:
        real = await db.scalar(select(User).where(User.email == "real@kjsindia.com"))
        coffee = Category(slug="t-coffee", name="Coffee")
        test_cat = Category(slug="autotest-cat", name="AUTOTEST Cat")
        mixed = Category(slug="autotest-mixed", name="AUTOTEST Mixed")  # holds a real product: stays
        db.add_all([coffee, test_cat, mixed])
        await db.flush()
        db.add_all(
            [
                Product(category_id=coffee.id, slug="real-coffee", name="Freeze-dried instant coffee"),
                Product(category_id=coffee.id, slug="autotest-best-1", name="AUTOTEST Best 1"),
                Product(category_id=test_cat.id, slug="autotest-best-2", name="AUTOTEST Best 2"),
                Product(category_id=mixed.id, slug="real-in-mixed", name="Real wafer"),
            ]
        )
        db.add_all(
            [
                HeroStat(number="400", label="Tons per day capacity"),
                HeroStat(number="10", label="AUTOTEST stat 0"),
            ]
        )
        lead = Lead(
            source="enquiry_form",
            name="AUTOTEST Buyer",
            consent=True,
            consent_at=datetime.now(timezone.utc),
            status="new",
            assigned_to=real.id,
        )
        db.add(lead)
        await db.flush()
        db.add(LeadNote(lead_id=lead.id, user_id=real.id, kind="note", text="x"))
        db.add_all(
            [
                Task(
                    title="Call back",
                    source="lead",
                    source_ref=f"lead:{lead.id}",
                    assignee_id=real.id,
                    created_by=real.id,
                ),
                Task(title="My own task", source="own", assignee_id=real.id, created_by=real.id),
            ]
        )
        db.add_all(
            [
                Notification(user_id=real.id, kind="lead.assigned", title="t"),
                Notification(user_id=real.id, kind="board.alert", title="kept"),
            ]
        )
        for owner_type, owner_id in (
            ("lead", str(lead.id)),
            ("product", "autotest-best-1"),
            ("product", "real-coffee"),
        ):
            db.add(
                StoredFile(
                    key=f"{owner_type}/{owner_id}",
                    name="f.png",
                    content_type="image/png",
                    size=1,
                    sha256="0" * 64,
                    owner_type=owner_type,
                    owner_id=owner_id,
                )
            )
        await db.commit()
    return (await _user("zap@kjsindia.com")).id


async def test_check_only_lists_and_changes_nothing(fake_firebase):
    zap = await _setup()
    r = await clean.run(admin_id=zap, **QUIET)
    c = r["counts"]
    assert c["rows"]["leads"] == 1 and c["rows"]["products"] == 2 and c["rows"]["hero_stats"] == 1
    assert c["names"]["categories"] == ["AUTOTEST Cat"]  # the mixed one holds a real product
    assert sorted(e for _, e, _, _ in c["people"]) == ["autotest.staff1@kjsindia.com", "zap@kjsindia.com"]
    assert (
        await _count("leads") == 1 and await _count("products", MINE_SQL) == 4 and fake_firebase.deleted == []
    )


async def test_apply_removes_only_test_data(fake_firebase):
    zap = await _setup()
    c = (await clean.run(admin_id=zap, **QUIET))["counts"]
    r = await clean.run(
        apply=True, site=settings.PUBLIC_BASE_URL, rows=c["total"], people=2, admin_id=zap, **QUIET
    )
    assert r["failed"] == [] and r["done"]
    assert await _count("leads") == 0 and await _count("lead_notes") == 0
    assert await _count("notifications") == 1  # only the lead one went
    assert (
        await _count("tasks", "source = 'lead'") == 0 and await _count("tasks", "title = 'My own task'") == 1
    )
    async with AsyncSessionLocal() as db:
        assert sorted((await db.scalars(select(Product.name).where(Product.slug.in_(MINE)))).all()) == [
            "Freeze-dried instant coffee",
            "Real wafer",
        ]
        assert sorted(
            (await db.scalars(select(Category.slug).where(Category.slug.in_(MINE_CATS)))).all()
        ) == ["autotest-mixed", "t-coffee"]
        assert "AUTOTEST stat 0" not in (await db.scalars(select(HeroStat.label))).all()
        gone = {
            f.owner_id
            for f in (await db.scalars(select(StoredFile).where(StoredFile.deleted_at.is_not(None)))).all()
        }
    assert (
        len(gone) == 2 and "autotest-best-1" in gone and "real-coffee" not in gone
    )  # the lead's and the test product's
    assert (await _user("real@kjsindia.com")).status == "active"  # real staff untouched
    assert (await _user("admin@kjsindia.com")).status == "active"
    assert (await _user(zap)).status == "disabled" and (await _user(zap)).email.endswith("@invalid")
    assert set(fake_firebase.deleted) == {uid_of("autotest.staff1@kjsindia.com"), uid_of("zap@kjsindia.com")}


async def test_wrong_numbers_change_nothing(fake_firebase):
    await _setup()
    c = (await clean.run(**QUIET))["counts"]
    for kw in (
        {"site": "https://other.example", "rows": c["total"], "people": 1},
        {"site": settings.PUBLIC_BASE_URL, "rows": c["total"] + 1, "people": 1},
        {"site": settings.PUBLIC_BASE_URL, "rows": c["total"], "people": 5},
    ):
        r = await clean.run(apply=True, **kw, **QUIET)
        assert r["failed"] and not r["done"]
    assert (
        await _count("leads") == 1 and await _count("products", MINE_SQL) == 4 and fake_firebase.deleted == []
    )


async def test_admins_are_never_touched_without_admin_id(fake_firebase):
    await _setup()
    c = (await clean.run(**QUIET))["counts"]
    assert [e for _, e, _, _ in c["people"]] == [
        "autotest.staff1@kjsindia.com"
    ]  # zap is an admin: not listed
