"""config/catalogue.ini [catalogue.groups]: categories shown inside another one, set without code.
The API counts and lists a parent's subcategories under it, hides them with it, and sends each category's
`parent` (the website builds its menu from that). A bad file is refused and the last good groups stay."""

import logging
import os
import time

import pytest
from sqlalchemy import select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.models.catalog import Category, Product
from tests.conftest import HDR, login, make_user

TODAY = {"confectionery": ["chocolate-bars", "wafers", "biscuits", "marshmallow-cakes"]}


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ini, "CONFIG_DIR", tmp_path)
    ini.reload_now()
    yield tmp_path
    monkeypatch.undo()
    ini.reload_now()  # back to the real files


def write(path, text):
    path.write_text(text, encoding="utf-8")
    t = time.time() + 1  # the modified time changes even on fast file systems
    os.utime(path, (t, t))


# ---------- the file ----------
def test_no_file_keeps_todays_groups(config_dir):
    assert ini.cfg().catalogue.groups == TODAY
    assert ini.cfg().catalogue.parent_of["wafers"] == "confectionery"


def test_the_repo_file_matches_todays_groups():
    # config/catalogue.ini (shipped) says the same as the default, so nothing changes on deploy
    assert ini.reload_now().catalogue.groups == TODAY


def test_a_new_group_needs_no_code(config_dir):
    write(
        config_dir / "catalogue.ini",
        "[catalogue]\n[catalogue.groups]\n"
        "confectionery = chocolate-bars, wafers\ntea = Green-Tea , black-tea, ; spaces, case and a trailing comma\n",
    )
    c = ini.reload_now().catalogue
    assert c.groups == {"confectionery": ["chocolate-bars", "wafers"], "tea": ["green-tea", "black-tea"]}
    assert c.parent_of == {
        "chocolate-bars": "confectionery",
        "wafers": "confectionery",
        "green-tea": "tea",
        "black-tea": "tea",
    }


def test_an_empty_groups_section_means_no_groups(config_dir):
    write(config_dir / "catalogue.ini", "[catalogue]\n[catalogue.groups]\n")
    assert ini.reload_now().catalogue.groups == {}


@pytest.mark.parametrize(
    "line, why",
    [
        ("tea = green-tea\ncoffee = green-tea", "in two groups"),
        ("tea = Green Tea", "not a category slug"),
        ("tea = tea, green-tea", "inside itself"),
        ("tea = green-tea\ngreen-tea = matcha", "one level only"),
        ("tea = green_tea", "not a category slug"),
        ("Tea = green-tea\ntea = black-tea", "twice"),
        ("tea = green-tea, green-tea", "twice in the tea group"),
    ],
)
def test_a_bad_group_is_refused_and_the_last_good_stays(config_dir, caplog, line, why):
    write(config_dir / "catalogue.ini", "[catalogue]\n[catalogue.groups]\ntea = green-tea\n")
    assert ini.reload_now().catalogue.groups == {"tea": ["green-tea"]}
    write(config_dir / "catalogue.ini", f"[catalogue]\n[catalogue.groups]\n{line}\n")
    with caplog.at_level(logging.ERROR, logger="app.config"):
        assert ini.reload_now().catalogue.groups == {"tea": ["green-tea"]}
    assert any(why in getattr(r, "reason", "") for r in caplog.records), [
        getattr(r, "reason", "") for r in caplog.records
    ]


def test_an_unknown_key_in_catalogue_is_refused(config_dir, caplog):
    write(config_dir / "catalogue.ini", "[catalogue]\ngrups = x\n")
    with caplog.at_level(logging.ERROR, logger="app.config"):
        assert ini.reload_now().catalogue.groups == TODAY
    assert any("catalogue.ini" in getattr(r, "reason", "") for r in caplog.records)


# ---------- the API follows the file, live ----------
async def _tea():
    async with AsyncSessionLocal() as db:
        for slug, name in (
            ("tea", "Tea"),
            ("green-tea", "Green tea"),
            ("wafers", "Wafers"),
            ("confectionery", "Confectionery"),
        ):
            db.add(Category(slug=slug, name=name, description="", sort_order=5, is_active=True))
        await db.flush()
        cats = {c.slug: c.id for c in (await db.scalars(select(Category))).all()}
        for slug, cat in (("sencha", "green-tea"), ("chai", "tea"), ("gofrey", "wafers")):
            db.add(Product(category_id=cats[cat], slug=slug, name=slug))
        await db.commit()
    return cats


async def _public(client):
    return {c["slug"]: c for c in (await client.get("/api/v1/public/categories")).json()}


async def test_public_categories_say_their_parent(client):
    await _tea()
    cats = await _public(client)
    assert cats["wafers"]["parent"] == "confectionery"  # today's group
    assert cats["tea"]["parent"] is None and cats["green-tea"]["parent"] is None  # no tea group yet
    assert cats["tea"]["product_count"] == 1


async def test_a_tea_group_from_the_file_changes_count_list_menu_and_hiding(client, config_dir):
    cats = await _tea()
    write(config_dir / "catalogue.ini", "[catalogue]\n[catalogue.groups]\ntea = green-tea\n")
    ini.reload_now()
    pub = await _public(client)
    assert pub["green-tea"]["parent"] == "tea"
    assert pub["wafers"]["parent"] is None  # confectionery's group is gone: wafers is top level now
    assert pub["tea"]["product_count"] == 2  # chai + sencha (its subcategory)
    prods = {
        p["slug"] for p in (await client.get("/api/v1/public/products", params={"category": "tea"})).json()
    }
    assert prods == {"chai", "sencha"}
    # Hiding Tea hides Green tea too (and keeps its own switch)
    await make_user("cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    await login(client, "cat@kjsindia.com")
    r = await client.patch(f"/api/v1/admin/categories/{cats['tea']}", json={"is_active": False}, headers=HDR)
    assert r.status_code == 200
    pub = await _public(client)
    assert "tea" not in pub and "green-tea" not in pub
    admin = {c["slug"]: c for c in (await client.get("/api/v1/admin/categories")).json()}
    assert admin["green-tea"]["is_active"] is True and admin["green-tea"]["visible"] is False
    assert admin["green-tea"]["parent"] == "tea"


async def test_a_parent_that_does_not_exist_leaves_its_children_on_the_site(client, config_dir):
    # A typo (teas) or a group written before its category exists: the children stay visible, at the top level
    await _tea()
    write(config_dir / "catalogue.ini", "[catalogue]\n[catalogue.groups]\nteas = green-tea\n")
    ini.reload_now()
    pub = await _public(client)
    assert (
        pub["green-tea"]["parent"] is None
    )  # no "teas" category: green-tea stays on the site, at the top level
    assert pub["tea"]["product_count"] == 1  # chai only: green-tea is not tea's child
    await make_user("cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    await login(client, "cat@kjsindia.com")
    admin = {c["slug"]: c for c in (await client.get("/api/v1/admin/categories")).json()}
    assert admin["green-tea"]["parent"] is None and admin["green-tea"]["visible"] is True


def test_the_groups_cant_come_from_an_env_var(config_dir, monkeypatch):
    monkeypatch.setenv("KJS__CATALOGUE__GROUPS", "tea=green-tea")
    c = ini.reload_now()
    assert c.catalogue.groups == TODAY  # ignored: the file (here: none, so today's groups) decides
    assert "catalogue.ini" not in ini.REFUSED
    assert any("KJS__CATALOGUE__GROUPS" in p and "only be set in" in p for p in ini.env_problems())
    row = next(
        r
        for r in ini.effective_with_sources()
        if r.get("key") == "catalogue.groups" or r.get("name") == "groups"
    )
    assert row.get("source") != "env"


@pytest.mark.parametrize("header", ["[catalogue.group]", "[Catalogue.Groups]", "[groups]"])
def test_a_misnamed_section_is_refused_never_silently_ignored(config_dir, caplog, header):
    write(config_dir / "catalogue.ini", "[catalogue]\n[catalogue.groups]\ntea = green-tea\n")
    assert ini.reload_now().catalogue.groups == {"tea": ["green-tea"]}
    write(config_dir / "catalogue.ini", f"[catalogue]\n{header}\n")
    with caplog.at_level(logging.ERROR, logger="app.config"):
        assert ini.reload_now().catalogue.groups == {"tea": ["green-tea"]}  # the last good groups stay
    assert any("catalogue.ini" in getattr(r, "reason", "") for r in caplog.records)
