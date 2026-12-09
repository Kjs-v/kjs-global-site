"""Website builder (Admin > Website builder): page sections (order, on/off) and client packs. Allowed and forbidden
users, the module switch, every refusal, and the website's view staying sane whatever is saved."""

import io
from datetime import datetime, timezone

import pytest
from PIL import Image
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.audit import AuditLog
from app.models.catalog import Category
from app.models.file import StoredFile
from app.models.site_builder import SiteSection
from app.services import site_builder_service
from tests.conftest import HDR, login, make_user

BUILDER = "builder@kjsindia.com"
ADMIN = "/api/v1/admin/site-builder"


@pytest.fixture
def env(monkeypatch):
    def set_(**values):
        for k, v in values.items():
            monkeypatch.setenv(k, str(v))
        ini.reload_now()

    yield set_
    monkeypatch.undo()
    ini.reload_now()


async def _builder(client, perms=("leads.view", "website.layout")):
    await make_user(BUILDER, permissions=list(perms))
    await login(client, BUILDER)


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGBA", (600, 800), (180, 120, 40, 255)).save(b, "PNG")
    return b.getvalue()


async def _photo(client, folder="client-packs"):
    return await client.post(
        "/api/v1/files",
        data={"owner_type": "website", "owner_id": folder, "is_public": "true"},
        files={"file": ("pack.png", _png(), "image/png")},
        headers=HDR,
    )


def _page(*pairs):
    return {"sections": [{"section": s, "is_active": on} for s, on in pairs]}


HOME_DEFAULT = list(site_builder_service.PAGES["home"])


# ---------- who may use it ----------
async def test_without_login_the_admin_routes_are_refused(client):
    assert (await client.get(f"{ADMIN}/pages")).status_code == 401


async def test_content_edit_alone_is_not_enough(client):
    await _builder(client, perms=("leads.view", "content.edit"))
    assert (await client.get(f"{ADMIN}/pages")).status_code == 403
    assert (
        await client.put(f"{ADMIN}/pages/home", json=_page(*[(s, True) for s in HOME_DEFAULT]), headers=HDR)
    ).status_code == 403
    assert (
        await client.post(f"{ADMIN}/packs", json={"name": "Nescafé Sunrise"}, headers=HDR)
    ).status_code == 403


async def test_with_website_layout_the_admin_routes_work(client):
    await _builder(client)
    r = await client.get(f"{ADMIN}/pages")
    assert r.status_code == 200
    assert [s["section"] for s in r.json()["pages"]["home"]] == HOME_DEFAULT


async def test_with_the_module_off_admin_routes_are_404_and_the_site_shows_the_default_order(client, env):
    await _builder(client)
    await client.put(
        f"{ADMIN}/pages/home",
        json=_page(("stats", True), ("home_hero", True), ("offer_line", False)),
        headers=HDR,
    )
    env(KJS__MODULES__WEBSITE_BUILDER="off")
    r = await client.get(f"{ADMIN}/pages")
    assert r.status_code == 404 and r.json()["code"] == "module_off"
    # The website never breaks because the builder is off: the default order, nothing hidden
    assert (await client.get("/api/v1/public/site-layout")).json()["home"] == HOME_DEFAULT


# ---------- pages ----------
async def test_no_rows_means_the_default_order(client):
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(SiteSection.id).limit(1))) is None  # tests start with empty tables
    layout = (await client.get("/api/v1/public/site-layout")).json()
    assert layout == {p: list(s) for p, s in site_builder_service.PAGES.items()}


async def test_reorder_and_hide_reach_the_website_and_are_audited(client):
    await _builder(client)
    body = _page(("stats", True), ("home_hero", True), ("offer_line", False))
    r = await client.put(f"{ADMIN}/pages/home", json=body, headers=HDR)
    assert r.status_code == 200, r.text
    assert (await client.get("/api/v1/public/site-layout")).json()["home"] == ["stats", "home_hero"]
    admin = (await client.get(f"{ADMIN}/pages")).json()["pages"]["home"]
    assert admin == [
        {"section": "stats", "is_active": True},
        {"section": "home_hero", "is_active": True},
        {"section": "offer_line", "is_active": False},
    ]
    # Other pages untouched
    assert (await client.get("/api/v1/public/site-layout")).json()["products"] == list(
        site_builder_service.PAGES["products"]
    )
    async with AsyncSessionLocal() as db:
        log = (await db.scalars(select(AuditLog).where(AuditLog.action == "site_page.saved"))).all()
    assert len(log) == 1 and log[0].entity_id == "home"
    assert log[0].after["sections"][2] == {"section": "offer_line", "is_active": False}


async def test_saving_again_replaces_the_order(client):
    await _builder(client)
    await client.put(
        f"{ADMIN}/pages/home",
        json=_page(("stats", True), ("home_hero", True), ("offer_line", True)),
        headers=HDR,
    )
    await client.put(
        f"{ADMIN}/pages/home",
        json=_page(("offer_line", True), ("stats", False), ("home_hero", True)),
        headers=HDR,
    )
    assert (await client.get("/api/v1/public/site-layout")).json()["home"] == ["offer_line", "home_hero"]
    async with AsyncSessionLocal() as db:
        assert (
            len((await db.scalars(select(SiteSection).where(SiteSection.page == "home"))).all()) == 3
        )  # no duplicate rows


@pytest.mark.parametrize(
    "pairs, code",
    [
        (
            (("home_hero", True), ("stats", True), ("offer_line", True), ("label_demo", True)),
            "unknown_section",
        ),  # another page's
        ((("home_hero", True), ("stats", True), ("offer_line", True), ("nope", True)), "unknown_section"),
        (
            (("home_hero", True), ("home_hero", False), ("stats", True), ("offer_line", True)),
            "repeated_section",
        ),
        ((("home_hero", True), ("stats", True)), "missing_section"),  # offer_line forgotten
        ((("home_hero", False), ("stats", False), ("offer_line", False)), "empty_page"),
    ],
)
async def test_bad_saves_are_refused_and_change_nothing(client, pairs, code):
    await _builder(client)
    r = await client.put(f"{ADMIN}/pages/home", json=_page(*pairs), headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == code, r.text
    assert (await client.get("/api/v1/public/site-layout")).json()["home"] == HOME_DEFAULT
    async with AsyncSessionLocal() as db:
        assert (await db.scalar(select(SiteSection.id).limit(1))) is None


@pytest.mark.parametrize(
    "body",
    [
        {"sections": []},
        {},
        {"sections": [{"section": "stats"}]},
        {"sections": [{"section": "", "is_active": True}]},
    ],
)
async def test_malformed_bodies_are_refused(client, body):
    await _builder(client)
    assert (await client.put(f"{ADMIN}/pages/home", json=body, headers=HDR)).status_code == 422


async def test_an_unknown_page_is_404(client):
    await _builder(client)
    r = await client.put(f"{ADMIN}/pages/blog", json=_page(("x", True)), headers=HDR)
    assert r.status_code == 404


async def test_a_section_added_in_code_later_shows_at_the_end(client, monkeypatch):
    await _builder(client)
    await client.put(
        f"{ADMIN}/pages/home",
        json=_page(("stats", True), ("home_hero", True), ("offer_line", True)),
        headers=HDR,
    )
    monkeypatch.setitem(site_builder_service.PAGES, "home", (*HOME_DEFAULT, "testimonials"))
    assert (await client.get("/api/v1/public/site-layout")).json()["home"] == [
        "stats",
        "home_hero",
        "offer_line",
        "testimonials",
    ]


async def test_a_section_removed_from_code_is_ignored(client, monkeypatch):
    await _builder(client)
    await client.put(
        f"{ADMIN}/pages/home",
        json=_page(("stats", True), ("home_hero", True), ("offer_line", True)),
        headers=HDR,
    )
    monkeypatch.setitem(site_builder_service.PAGES, "home", ("home_hero", "stats"))
    assert (await client.get("/api/v1/public/site-layout")).json()["home"] == ["stats", "home_hero"]


# ---------- client packs ----------
async def test_a_pack_shows_on_the_website_only_with_a_live_photo_and_switched_on(client):
    await _builder(client)
    up = await _photo(client)
    assert up.status_code == 201, up.text
    fid = up.json()["id"]
    r = await client.post(
        f"{ADMIN}/packs",
        json={"name": "Nescafé Sunrise", "client": "Nestlé", "photo_file_id": fid, "sort_order": 2},
        headers=HDR,
    )
    assert r.status_code == 201, r.text
    await client.post(f"{ADMIN}/packs", json={"name": "No photo yet", "sort_order": 0}, headers=HDR)
    await client.post(
        f"{ADMIN}/packs", json={"name": "Switched off", "photo_file_id": fid, "is_active": False}, headers=HDR
    )
    assert (await client.get("/api/v1/public/client-packs")).json() == [
        {
            "name": "Nescafé Sunrise",
            "client": "Nestlé",
            "photo": f"/api/v1/public/files/{fid}",
            "category": None,
        }
    ]
    admin = (await client.get(f"{ADMIN}/packs")).json()
    assert len(admin["packs"]) == 3  # the admin sees all
    s = (
        ini.cfg().website_builder
    )  # the screen's limits: whatever the ini says (never a second copy of the number)
    assert (admin["max_packs"], admin["name_max"], admin["client_max"]) == (
        s.client_packs_max,
        s.pack_name_max,
        site_builder_service.CLIENT_MAX,
    )
    # The photo removed (a file delete is soft: deleted_at is set once approved): the pack disappears from the
    # website, never a broken picture
    async with AsyncSessionLocal() as db:
        f = await db.get(StoredFile, fid)
        f.deleted_at = datetime.now(timezone.utc)
        await db.commit()
    assert (await client.get("/api/v1/public/client-packs")).json() == []


async def test_a_pack_carries_its_category_and_hides_with_it(client):
    """0046: a pack of a category shows that category's slug; a category switched off hides its packs; no category =
    general (always shown); a missing category is refused; the admin screen gets the categories for its dropdown."""
    await _builder(client)
    fid = (await _photo(client)).json()["id"]
    async with AsyncSessionLocal() as db:
        on, off = Category(slug="t-on", name="T On"), Category(slug="t-off", name="T Off", is_active=False)
        db.add_all([on, off])
        await db.commit()
        on_id, off_id = on.id, off.id
    for name, cat, order in (("General", None, 0), ("Coffee pack", on_id, 1), ("Hidden pack", off_id, 2)):
        r = await client.post(
            f"{ADMIN}/packs",
            json={"name": name, "photo_file_id": fid, "category_id": cat, "sort_order": order},
            headers=HDR,
        )
        assert r.status_code == 201, r.text
    got = (await client.get("/api/v1/public/client-packs")).json()
    assert [(p["name"], p["category"]) for p in got] == [("General", None), ("Coffee pack", "t-on")]
    admin = (await client.get(f"{ADMIN}/packs")).json()
    assert {c["id"] for c in admin["categories"]} >= {on_id, off_id}
    assert [p["category_id"] for p in admin["packs"]] == [
        None,
        on_id,
        off_id,
    ]  # the admin sees all, with their category
    pid = admin["packs"][1]["id"]
    bad = await client.patch(f"{ADMIN}/packs/{pid}", json={"category_id": 999999}, headers=HDR)
    assert bad.status_code == 422 and bad.json()["code"] == "bad_category"
    ok = await client.patch(
        f"{ADMIN}/packs/{pid}", json={"category_id": None}, headers=HDR
    )  # back to general
    assert ok.status_code == 200 and ok.json()["category_id"] is None
    async with AsyncSessionLocal() as db:  # a category deleted later: its packs become general, never broken
        await db.delete(await db.get(Category, off_id))
        await db.commit()
    assert [p["name"] for p in (await client.get("/api/v1/public/client-packs")).json()] == [
        "General",
        "Coffee pack",
        "Hidden pack",
    ]


async def test_a_pack_hides_with_a_switched_off_parent_category(client):
    """hidden_slugs: a pack in a subcategory (config/catalogue.ini groups: wafers sits inside confectionery) hides while
    the parent is off, like that subcategory's products, and comes back with it. A general pack stays either way."""
    await _builder(client)
    fid = (await _photo(client)).json()["id"]
    async with AsyncSessionLocal() as db:
        cats = {
            c.slug: c
            for c in (
                await db.scalars(select(Category).where(Category.slug.in_(["confectionery", "wafers"])))
            ).all()
        }
        for slug in ("confectionery", "wafers"):
            if slug not in cats:
                cats[slug] = Category(slug=slug, name=slug.title())
                db.add(cats[slug])
            cats[slug].is_active = True
        await db.commit()
        parent_id, child_id = cats["confectionery"].id, cats["wafers"].id
    await client.post(
        f"{ADMIN}/packs", json={"name": "General", "photo_file_id": fid, "sort_order": 0}, headers=HDR
    )
    await client.post(
        f"{ADMIN}/packs",
        json={"name": "Wafer pack", "photo_file_id": fid, "category_id": child_id, "sort_order": 1},
        headers=HDR,
    )

    def names(r):
        return [p["name"] for p in r.json()]

    assert names(await client.get("/api/v1/public/client-packs")) == ["General", "Wafer pack"]

    async def parent(on: bool):
        async with AsyncSessionLocal() as db:
            (await db.get(Category, parent_id)).is_active = on
            await db.commit()

    await parent(False)
    assert names(await client.get("/api/v1/public/client-packs")) == [
        "General"
    ]  # the subcategory's own switch is on
    await parent(True)
    assert names(await client.get("/api/v1/public/client-packs")) == ["General", "Wafer pack"]


async def test_a_category_gone_at_save_time_is_a_422_never_a_500(client, monkeypatch):
    """The category passes the check, then is gone when the pack is written (deleted in between): the database's
    refusal comes back as bad_category. Simulated by letting the check see a category that isn't there."""
    from sqlalchemy.ext.asyncio import AsyncSession

    await _builder(client)
    real_get = AsyncSession.get

    async def get(self, entity, ident, *a, **k):
        if entity is Category and ident == 999999:
            return Category(id=999999, slug="gone", name="Gone")  # "there" at the check only
        return await real_get(self, entity, ident, *a, **k)

    monkeypatch.setattr(AsyncSession, "get", get)
    r = await client.post(f"{ADMIN}/packs", json={"name": "Late pack", "category_id": 999999}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "bad_category", r.text
    assert (await client.get(f"{ADMIN}/packs")).json()["packs"] == []  # nothing half-saved


async def test_packs_come_in_their_order(client):
    await _builder(client)
    fid = (await _photo(client)).json()["id"]
    for name, order in (("C", 3), ("A", 1), ("B", 2)):
        await client.post(
            f"{ADMIN}/packs",
            json={"name": f"Pack {name}", "photo_file_id": fid, "sort_order": order},
            headers=HDR,
        )
    assert [p["name"] for p in (await client.get("/api/v1/public/client-packs")).json()] == [
        "Pack A",
        "Pack B",
        "Pack C",
    ]


async def test_the_on_limit_counts_only_packs_switched_on(client, env):
    env(KJS__WEBSITE_BUILDER__CLIENT_PACKS_MAX=2)
    await _builder(client)
    a = (await client.post(f"{ADMIN}/packs", json={"name": "Pack A"}, headers=HDR)).json()["id"]
    await client.post(f"{ADMIN}/packs", json={"name": "Pack B"}, headers=HDR)
    r = await client.post(f"{ADMIN}/packs", json={"name": "Pack C"}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "too_many_packs"
    assert (
        await client.post(f"{ADMIN}/packs", json={"name": "Pack D", "is_active": False}, headers=HDR)
    ).status_code == 201
    assert (
        await client.patch(f"{ADMIN}/packs/{a}", json={"name": "Pack A2"}, headers=HDR)
    ).status_code == 200  # editing an on pack
    await client.patch(f"{ADMIN}/packs/{a}", json={"is_active": False}, headers=HDR)
    d = [p for p in (await client.get(f"{ADMIN}/packs")).json()["packs"] if p["name"] == "Pack D"][0]["id"]
    assert (
        await client.patch(f"{ADMIN}/packs/{d}", json={"is_active": True}, headers=HDR)
    ).status_code == 200  # room again


async def test_pack_name_limits(client, env):
    env(KJS__WEBSITE_BUILDER__PACK_NAME_MAX=10)
    await _builder(client)
    assert (await client.post(f"{ADMIN}/packs", json={"name": "Exactly 10"}, headers=HDR)).status_code == 201
    r = await client.post(f"{ADMIN}/packs", json={"name": "Eleven char"}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "too_long"
    r = await client.post(f"{ADMIN}/packs", json={"name": "  x  "}, headers=HDR)
    assert r.status_code == 422  # spaces don't count as a name


async def test_a_photo_from_the_wrong_place_is_refused(client):
    await _builder(client)
    r = await client.post(f"{ADMIN}/packs", json={"name": "Ghost", "photo_file_id": 99999}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "bad_image"
    # A hero picture can't be a pack photo (and website.layout can't upload hero pictures at all)
    assert (await _photo(client, folder="hero")).status_code == 403


async def test_content_edit_cant_upload_pack_photos(client):
    await _builder(client, perms=("leads.view", "content.edit"))
    assert (await _photo(client)).status_code == 403


async def test_edit_rules_and_delete(client):
    await _builder(client)
    pid = (
        await client.post(f"{ADMIN}/packs", json={"name": "Horlicks Jar", "client": "Unilever"}, headers=HDR)
    ).json()["id"]
    assert (await client.patch(f"{ADMIN}/packs/{pid}", json={"name": None}, headers=HDR)).status_code == 422
    assert (
        await client.patch(f"{ADMIN}/packs/999999", json={"name": "X pack"}, headers=HDR)
    ).status_code == 404
    assert (
        await client.patch(f"{ADMIN}/packs/{pid}", json={"sort_order": -1}, headers=HDR)
    ).status_code == 422
    assert (await client.delete(f"{ADMIN}/packs/{pid}", headers=HDR)).status_code == 204
    assert (await client.delete(f"{ADMIN}/packs/{pid}", headers=HDR)).status_code == 404
    async with AsyncSessionLocal() as db:
        actions = [
            a.action
            for a in (await db.scalars(select(AuditLog).where(AuditLog.entity_type == "client_pack"))).all()
        ]
    assert actions == ["client_pack.saved", "client_pack.deleted"]


def test_migration_0042_keeps_its_frozen_defaults():
    # 0042 is applied history: never edit it. A section added to PAGES later needs no migration (it shows at the end,
    # on: test_a_section_added_in_code_later_shows_at_the_end). This only stops 0042 itself from being changed.
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0042_site_builder.py"
    spec = importlib.util.spec_from_file_location("m0042", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.DEFAULTS == {
        "home": ["home_hero", "stats", "offer_line"],
        "products": ["product_tabs", "featured_ring", "category_tiles", "product_lists"],
        "category": ["product_tabs", "product_list", "client_packs"],
        "product": ["product_intro", "type_nav", "pack_picker", "moq_flow", "enquiry"],
        "private_label": ["product_tabs", "label_demo", "label_route", "enquiry"],
    }


# ---------- review pass 1 ----------
@pytest.mark.parametrize("body", [{"name": "X pack"}, {"sort_order": 1}])
async def test_patching_pack_zero_is_404_never_a_new_pack(client, body):
    await _builder(client)
    r = await client.patch(f"{ADMIN}/packs/0", json=body, headers=HDR)
    assert r.status_code in (404, 422), r.text
    assert (await client.get(f"{ADMIN}/packs")).json()["packs"] == []
    assert (await client.delete(f"{ADMIN}/packs/0", headers=HDR)).status_code in (404, 422)


async def test_pack_photos_follow_the_website_builder_switch_not_website_admin(client, env):
    await _builder(client)
    env(KJS__MODULES__WEBSITE_ADMIN="off", KJS__MODULES__WEBSITE_BUILDER="on")
    r = await _photo(client)
    assert r.status_code == 201, r.text  # the builder works with the old website admin area off
    env(KJS__MODULES__WEBSITE_ADMIN="on", KJS__MODULES__WEBSITE_BUILDER="off")
    r = await _photo(client)
    assert r.status_code == 404 and r.json()["code"] == "module_off"


async def test_a_photo_made_non_public_later_hides_its_pack(client):
    await _builder(client)
    fid = (await _photo(client)).json()["id"]
    await client.post(f"{ADMIN}/packs", json={"name": "Boost Jar", "photo_file_id": fid}, headers=HDR)
    assert len((await client.get("/api/v1/public/client-packs")).json()) == 1
    async with AsyncSessionLocal() as db:
        f = await db.get(StoredFile, fid)
        f.is_public = False
        await db.commit()
    assert (await client.get("/api/v1/public/client-packs")).json() == []


async def test_two_first_saves_of_a_page_at_once_both_work(client):
    # No rows yet for the page (nothing to lock): the page-name lock makes the second wait, never a 500
    import asyncio

    await _builder(client)
    a = _page(("stats", True), ("home_hero", True), ("offer_line", True))
    b = _page(("offer_line", True), ("home_hero", True), ("stats", True))
    r1, r2 = await asyncio.gather(
        client.put(f"{ADMIN}/pages/home", json=a, headers=HDR),
        client.put(f"{ADMIN}/pages/home", json=b, headers=HDR),
    )
    assert (r1.status_code, r2.status_code) == (200, 200), (r1.text, r2.text)
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(SiteSection).where(SiteSection.page == "home"))).all()) == 3


# ---------- review pass 2 ----------
async def test_two_packs_switched_on_at_once_never_pass_the_limit(client, env):
    import asyncio

    env(KJS__WEBSITE_BUILDER__CLIENT_PACKS_MAX=1)
    await _builder(client)
    r1, r2 = await asyncio.gather(
        client.post(f"{ADMIN}/packs", json={"name": "Pack A"}, headers=HDR),
        client.post(f"{ADMIN}/packs", json={"name": "Pack B"}, headers=HDR),
    )
    assert sorted([r1.status_code, r2.status_code]) == [201, 422], (r1.text, r2.text)
    assert len([p for p in (await client.get(f"{ADMIN}/packs")).json()["packs"] if p["is_active"]]) == 1


async def test_an_empty_edit_changes_nothing_and_writes_no_audit_row(client):
    await _builder(client)
    pid = (await client.post(f"{ADMIN}/packs", json={"name": "Boost Jar"}, headers=HDR)).json()["id"]
    r = await client.patch(f"{ADMIN}/packs/{pid}", json={}, headers=HDR)
    assert r.status_code == 200 and r.json()["name"] == "Boost Jar"
    async with AsyncSessionLocal() as db:
        n = len((await db.scalars(select(AuditLog).where(AuditLog.entity_type == "client_pack"))).all())
    assert n == 1  # only the create


async def test_the_no_empty_fields_rule_is_in_the_service():
    from app.core.errors import AppError

    for field in ("name", "client", "is_active", "sort_order"):
        with pytest.raises(AppError):
            await site_builder_service.save_pack(None, None, 1, {field: None})


# ---------- review pass 3 ----------
@pytest.mark.parametrize("level", ["admin", "off"])
async def test_unless_the_area_is_on_visitors_get_the_default_order_and_no_packs(client, env, level):
    await _builder(client)
    fid = (await _photo(client)).json()["id"]
    await client.post(f"{ADMIN}/packs", json={"name": "Boost Jar", "photo_file_id": fid}, headers=HDR)
    await client.put(
        f"{ADMIN}/pages/home",
        json=_page(("stats", True), ("home_hero", True), ("offer_line", False)),
        headers=HDR,
    )
    env(KJS__MODULES__WEBSITE_BUILDER=level)
    # The public site can't tell an admin from a visitor: "admin" (try it first) must not publish anything
    assert (await client.get("/api/v1/public/site-layout")).json()["home"] == HOME_DEFAULT
    assert (await client.get("/api/v1/public/client-packs")).json() == []


async def test_an_edit_reply_never_shows_a_removed_photo(client):
    await _builder(client)
    fid = (await _photo(client)).json()["id"]
    pid = (
        await client.post(f"{ADMIN}/packs", json={"name": "Boost Jar", "photo_file_id": fid}, headers=HDR)
    ).json()["id"]
    async with AsyncSessionLocal() as db:
        f = await db.get(StoredFile, fid)
        f.deleted_at = datetime.now(timezone.utc)
        await db.commit()
    for body in ({"name": "Boost Jar 2"}, {}):
        r = await client.patch(f"{ADMIN}/packs/{pid}", json=body, headers=HDR)
        assert r.status_code == 200 and r.json()["photo"] is None, (body, r.json())


async def test_a_name_with_spaces_around_it_is_measured_after_trimming(client, env):
    env(KJS__WEBSITE_BUILDER__PACK_NAME_MAX=80)
    await _builder(client)
    name = "N" * 78
    r = await client.post(f"{ADMIN}/packs", json={"name": f"  {name}  "}, headers=HDR)
    assert r.status_code == 201 and r.json()["name"] == name, r.text


@pytest.mark.parametrize(
    "body, code", [({"name": "N" * 10_000}, "too_long"), ({"name": "Pack", "client": "C" * 61}, "too_long")]
)
async def test_very_long_texts_are_refused_cleanly(client, body, code):
    await _builder(client)
    r = await client.post(f"{ADMIN}/packs", json=body, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == code, r.text
    assert (await client.get(f"{ADMIN}/packs")).json()["packs"] == []
