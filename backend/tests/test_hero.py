"""The home page's numbers (Admin > Website > Hero): public in order, limits, permissions; and the website picture folder
"hero" (kept: its old pictures stay served; uploads are still checked). The banner slides went at go-live (D10)."""

import io

from PIL import Image

from tests.conftest import HDR, login, signed_in


def _jpeg(w: int, h: int) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 150, 60)).save(b, "JPEG", quality=95)
    return b.getvalue()


async def _upload(client, data: bytes, name: str = "pack.jpg"):
    return await client.post(
        "/api/v1/files",
        data={"owner_type": "website", "owner_id": "hero", "is_public": "true"},
        files={"file": (name, data, "image/jpeg")},
        headers=HDR,
    )


async def test_public_hero_has_only_numbers_and_is_empty_until_added(client):
    # No slides any more; no numbers yet: the home page leaves its numbers section out
    assert (await client.get("/api/v1/public/hero")).json() == {"stats": []}


async def test_the_slide_routes_are_gone(client):
    await signed_in(client, "web@kjsindia.com", permissions=["leads.view", "content.edit"])
    assert (
        await client.post("/api/v1/content/hero/slides", json={"title": "Old"}, headers=HDR)
    ).status_code in (404, 405)
    assert "slides" not in (await client.get("/api/v1/content/hero")).json()


async def test_only_pictures_can_be_uploaded_for_the_hero(client):
    await signed_in(client, "web@kjsindia.com", permissions=["leads.view", "content.edit"])
    r = await client.post(
        "/api/v1/files",
        data={"owner_type": "website", "owner_id": "hero", "is_public": "true"},
        files={"file": ("sheet.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")},
        headers=HDR,
    )
    assert r.status_code == 422
    assert (await _upload(client, b"not really a jpeg")).status_code == 422


async def test_stat_limit_from_site_ui_ini(client, monkeypatch):
    from app.core.config import ini

    monkeypatch.setenv("KJS__SITE_UI__HERO_MAX_STATS", "1")
    ini.reload_now()
    await signed_in(client, "web@kjsindia.com", permissions=["leads.view", "content.edit"])
    assert (
        await client.post(
            "/api/v1/content/hero/stats", json={"number": "24", "label": "items to choose from"}, headers=HDR
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/v1/content/hero/stats", json={"number": "5", "label": "product families"}, headers=HDR
        )
    ).status_code == 422
    # A switched-off number can still be saved (ready for later)
    assert (
        await client.post(
            "/api/v1/content/hero/stats",
            json={"number": "9", "label": "later", "is_active": False},
            headers=HDR,
        )
    ).status_code == 201


async def test_stats_are_public_in_order(client):
    await signed_in(client, "web@kjsindia.com", permissions=["leads.view", "content.edit"])
    await client.post(
        "/api/v1/content/hero/stats",
        json={"number": "0.9–3 g", "label": "precise stick-pack fills", "sort_order": 2},
        headers=HDR,
    )
    await client.post(
        "/api/v1/content/hero/stats",
        json={"number": "24", "label": "items to choose from", "sort_order": 1},
        headers=HDR,
    )
    assert (await client.get("/api/v1/public/hero")).json()["stats"] == [
        {"number": "24", "label": "items to choose from"},
        {"number": "0.9–3 g", "label": "precise stick-pack fills"},
    ]


async def test_hero_admin_needs_content_edit(client):
    await signed_in(client, "e@kjsindia.com")
    assert (await client.get("/api/v1/content/hero")).status_code == 403
    assert (
        await client.post("/api/v1/content/hero/stats", json={"number": "1", "label": "nope"}, headers=HDR)
    ).status_code == 403
    # Nor can they put pictures in the hero folder
    assert (await _upload(client, _jpeg(100, 100))).status_code == 403


async def test_blank_stat_is_refused_after_cleaning(client):
    await signed_in(client, "web@kjsindia.com", permissions=["leads.view", "content.edit"])
    # "   " passes a min_length check, then becomes "" when cleaned: refused
    assert (
        await client.post("/api/v1/content/hero/stats", json={"number": " ", "label": "    "}, headers=HDR)
    ).status_code == 422


async def test_stat_edit_and_delete_need_content_edit(client):
    await signed_in(client, "web@kjsindia.com", permissions=["leads.view", "content.edit"])
    n = (
        await client.post(
            "/api/v1/content/hero/stats", json={"number": "24", "label": "items to choose"}, headers=HDR
        )
    ).json()
    client.cookies.clear()
    await signed_in(client, "e@kjsindia.com")
    assert (
        await client.patch(f"/api/v1/content/hero/stats/{n['id']}", json={"label": "changed"}, headers=HDR)
    ).status_code == 403
    assert (await client.delete(f"/api/v1/content/hero/stats/{n['id']}", headers=HDR)).status_code == 403
    client.cookies.clear()
    await login(client, "web@kjsindia.com")
    assert (await client.delete(f"/api/v1/content/hero/stats/{n['id']}", headers=HDR)).status_code == 204


async def test_stat_zero_is_not_found_and_animations_are_refused(client):
    await signed_in(client, "web@kjsindia.com", permissions=["leads.view", "content.edit"])
    assert (
        await client.patch("/api/v1/content/hero/stats/0", json={"label": "Unexpected"}, headers=HDR)
    ).status_code == 404
    frames = [Image.new("RGB", (50, 50), c) for c in ((255, 0, 0), (0, 0, 255))]
    b = io.BytesIO()
    frames[0].save(b, "WEBP", save_all=True, append_images=frames[1:], duration=200)
    r = await client.post(
        "/api/v1/files",
        data={"owner_type": "website", "owner_id": "hero", "is_public": "true"},
        files={"file": ("moving.webp", b.getvalue(), "image/webp")},
        headers=HDR,
    )
    assert r.status_code == 422
