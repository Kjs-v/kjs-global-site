from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.catalog import Category, Product
from app.seed_catalogue import BEVERAGES, CATALOGUE_CATEGORIES, PRODUCTS, add_catalogue

IMAGES = Path(__file__).parent.parent.parent / "frontend" / "public" / "images" / "products"
# The same line format the home page reads back (frontend/src/features/catalogue/catalogue.ts)


async def test_catalogue_seed_adds_once_and_keeps_old_categories(client):
    async with AsyncSessionLocal() as db:
        db.add(
            Category(slug="health-drinks", name="Health drinks", sort_order=3, is_active=True)
        )  # from app.seed
        await db.commit()
        await add_catalogue(db)
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)  # second run adds nothing

    products = (await client.get("/api/v1/public/products")).json()
    every = PRODUCTS + BEVERAGES
    assert len(products) == len(every) == len({p["slug"] for p in every})
    cats = {c["slug"]: c["product_count"] for c in (await client.get("/api/v1/public/categories")).json()}
    # The original categories are kept and get the coffee catalogue's products
    assert cats["coffee"] == sum(p["cat"] == "coffee" for p in BEVERAGES) == 4
    assert cats["health-drinks"] == 1
    assert sum(cats[slug] for slug, *_ in CATALOGUE_CATEGORIES) == len(every) - 5


async def test_catalogue_seed_works_on_a_fresh_database(client):
    # app.seed hasn't run: Coffee and Health drinks are created, so no product is skipped
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)
    cats = {c["slug"]: c["product_count"] for c in (await client.get("/api/v1/public/categories")).json()}
    assert cats["coffee"] == 4 and cats["health-drinks"] == 1
    assert len((await client.get("/api/v1/public/products")).json()) == len(PRODUCTS) + len(BEVERAGES)


async def test_catalogue_seed_never_overwrites_admin_edits(client):
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)
    async with AsyncSessionLocal() as db:
        p = await db.scalar(select(Product).where(Product.slug == "pacho-chocolate-bar"))
        p.name = "Renamed by admin"
        await db.commit()
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)
    r = await client.get("/api/v1/public/products/pacho-chocolate-bar")
    assert r.json()["name"] == "Renamed by admin"


async def test_catalogue_products_carry_every_item(client):
    # Since R19 the items are their own field, not "• Item" lines in the description
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)
    confectionery = {p["slug"]: p for p in PRODUCTS}  # the coffee catalogue has no item numbers
    for p in (await client.get("/api/v1/public/products")).json():
        assert "• " not in p["description"] and len(p["pack_formats"]) <= 255, p["slug"]
        if p["slug"] in confectionery:
            assert [i["no"] for i in p["items"]] == [str(x[0]) for x in confectionery[p["slug"]]["items"]], p[
                "slug"
            ]


def test_every_catalogue_product_has_its_picture():
    if not IMAGES.is_dir():
        pytest.skip("frontend folder not available (e.g. tests run inside the API image)")
    missing = [p["slug"] for p in PRODUCTS + BEVERAGES if not (IMAGES / f"{p['slug']}.jpg").is_file()]
    assert missing == []


async def test_confectionery_includes_its_subcategories(client):
    # Confectionery has no products of its own: its count and its page show the four subcategories'
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)
    cats = {c["slug"]: c["product_count"] for c in (await client.get("/api/v1/public/categories")).json()}
    subs = ["chocolate-bars", "wafers", "biscuits", "marshmallow-cakes"]
    assert cats["confectionery"] == sum(cats[s] for s in subs) > 0
    assert (await client.get("/api/v1/public/categories/confectionery")).json()["product_count"] == cats[
        "confectionery"
    ]
    listed = (await client.get("/api/v1/public/products?category=confectionery")).json()
    assert len(listed) == cats["confectionery"] and {p["category_slug"] for p in listed} <= set(subs)
    # A subcategory still lists only its own products
    assert len((await client.get("/api/v1/public/products?category=wafers")).json()) == cats["wafers"]


async def test_a_fresh_database_starts_with_tea_hidden(client):
    """Migration 0030 hides Tea on existing databases; the seeds create it hidden on a new one, and a second
    run doesn't switch it back on."""
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)
    async with AsyncSessionLocal() as db:
        await add_catalogue(db)
        tea = await db.scalar(select(Category).where(Category.slug == "tea"))
    assert tea is not None and tea.is_active is False
    assert "tea" not in {c["slug"] for c in (await client.get("/api/v1/public/categories")).json()}
