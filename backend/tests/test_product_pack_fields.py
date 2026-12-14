"""D3: a product's pack fields (blends, bulk sizes, pack kinds): lists of short words, checked on save, shown on the
website's product page. Edited in Admin > Products (catalog.edit)."""

import pytest
from sqlalchemy import update

from app.core.config.ini import cfg
from app.core.database import AsyncSessionLocal as SessionLocal
from app.models.catalog import Product
from tests.conftest import HDR, signed_in

FIELDS = ("blends", "bulk_sizes", "pack_kinds")


async def _add(client, **extra):
    r = await client.post(
        "/api/v1/admin/products",
        headers=HDR,
        json={"category_slug": "coffee", "name": "Pack Coffee", **extra},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_new_product_has_empty_lists_and_the_lists_are_saved_trimmed(client):
    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client)
    assert [p[f] for f in FIELDS] == [[], [], []]
    p = await _add(
        client,
        name="Pack Coffee 2",
        blends=["  Classic ", "Strong"],
        bulk_sizes=["25 kg bag"],
        pack_kinds=["Stick pack", "Jar"],
    )
    assert (p["blends"], p["bulk_sizes"], p["pack_kinds"]) == (
        ["Classic", "Strong"],
        ["25 kg bag"],
        ["Stick pack", "Jar"],
    )
    public = (await client.get(f"/api/v1/public/products/{p['slug']}")).json()
    assert public["pack_kinds"] == ["Stick pack", "Jar"]


async def test_a_pasted_no_break_space_is_a_plain_space(client):
    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client, bulk_sizes=["25\u00a0kg bag", "\u202f1\u2009t tote\u00a0"])
    assert p["bulk_sizes"] == ["25 kg bag", "1 t tote"]


async def test_an_edit_changes_only_the_list_sent(client):
    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client, blends=["Classic"], pack_kinds=["Jar"])
    r = await client.patch(
        f"/api/v1/admin/products/{p['id']}", headers=HDR, json={"blends": ["Classic", "Gold"]}
    )
    assert r.status_code == 200
    assert (r.json()["blends"], r.json()["pack_kinds"]) == (["Classic", "Gold"], ["Jar"])
    r = await client.patch(f"/api/v1/admin/products/{p['id']}", headers=HDR, json={"pack_kinds": []})
    assert r.json()["pack_kinds"] == [], "an empty list clears it"


@pytest.mark.parametrize(
    "bad",
    [
        {"blends": [""]},  # empty after trimming
        {"blends": ["   "]},
        "too long",  # one character over pack_word_max (built from the ini)
        {"bulk_sizes": ["25 kg, 50 kg"]},  # Admin writes the list with commas: a comma would split it
        {"pack_kinds": ["Jar|Tin"]},
        {"pack_kinds": ["Jar\nTin"]},
        {"pack_kinds": ["Stick\u2028pack"]},  # other line breaks and control characters too
        {"pack_kinds": ["Jar\x85Tin"]},
        {"pack_kinds": ["Jar\vTin"]},
        {"pack_kinds": ["Jar\x00"]},
        {"pack_kinds": ["Jar\u200bTin"]},  # a zero-width space: invisible, refused
        {"blends": ["Gold", "gold"]},  # twice (case doesn't matter)
        "too many",  # one entry over pack_words_max
        {"blends": "Classic"},  # not a list
        {"blends": [42]},
        {"blends": None},  # null is not "empty": refused on an edit
    ],
)
async def test_a_wrong_list_is_refused_not_dropped(client, bad):
    limits = cfg().catalogue
    if bad == "too long":
        bad = {"blends": ["x" * (limits.pack_word_max + 1)]}
    elif bad == "too many":
        bad = {"blends": [f"b{i}" for i in range(limits.pack_words_max + 1)]}
    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client, blends=["Classic"])
    r = await client.patch(f"/api/v1/admin/products/{p['id']}", headers=HDR, json=bad)
    assert r.status_code == 422, (bad, r.text)
    still = (await client.get(f"/api/v1/public/products/{p['slug']}")).json()
    assert still["blends"] == ["Classic"]


async def test_odd_stored_values_never_break_a_product(client):
    """A hand edit of the database (not a list, junk inside): the product still shows, junk skipped."""
    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client)
    async with SessionLocal() as db:
        await db.execute(
            update(Product)
            .where(Product.id == p["id"])
            .values(blends={"x": 1}, bulk_sizes=["25 kg", 7, None, "  ", "25 kg"], pack_kinds="Jar")
        )
        await db.commit()
    got = await client.get(f"/api/v1/public/products/{p['slug']}")
    assert got.status_code == 200
    assert (got.json()["blends"], got.json()["bulk_sizes"], got.json()["pack_kinds"]) == ([], ["25 kg"], [])
    assert (await client.get("/api/v1/public/products")).status_code == 200


async def test_a_stored_entry_a_save_would_refuse_is_not_shown(client):
    """Admin shows a list as one comma line: a stored "25 kg, 50 kg" would be split in two by the next save without
    the admin touching it. Such an entry (comma, "|", line break) is skipped when read, like other junk."""
    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client, bulk_sizes=["25 kg bag"])
    async with SessionLocal() as db:
        await db.execute(
            update(Product)
            .where(Product.id == p["id"])
            .values(bulk_sizes=["25 kg, 50 kg", "Tote|Bag", "Line\nbreak", "25 kg bag", "x" * 60])
        )
        await db.commit()
    got = (await client.get(f"/api/v1/public/products/{p['slug']}")).json()
    assert got["bulk_sizes"] == ["25 kg bag", "x" * 60], "a long entry saved under an older limit still shows"


async def test_the_limits_come_from_catalogue_ini(client, monkeypatch):
    from app.core.config import ini

    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client)
    monkeypatch.setenv("KJS__CATALOGUE__PACK_WORDS_MAX", "2")
    monkeypatch.setenv("KJS__CATALOGUE__PACK_WORD_MAX", "10")
    ini.reload_now()
    try:
        url = f"/api/v1/admin/products/{p['id']}"
        assert (await client.patch(url, headers=HDR, json={"blends": ["A", "B", "C"]})).status_code == 422
        assert (await client.patch(url, headers=HDR, json={"blends": ["x" * 11]})).status_code == 422
        assert (await client.patch(url, headers=HDR, json={"blends": ["A", "x" * 10]})).status_code == 200
    finally:
        monkeypatch.undo()
        ini.reload_now()


async def test_only_catalog_edit_can_change_them(client):
    await signed_in(client, "cat@kjsindia.com", permissions=["leads.view", "catalog.edit"])
    p = await _add(client)
    await signed_in(client, "sales@kjsindia.com", permissions=["leads.view"])
    r = await client.patch(f"/api/v1/admin/products/{p['id']}", headers=HDR, json={"blends": ["Hack"]})
    assert r.status_code == 403
