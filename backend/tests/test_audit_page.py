"""Activity log in pages (/admin/audit/page): page size from config/audit.ini, newest first."""

import pytest

from app.core.config import ini
from app.core.config.ini_models import AuditIni
from app.core.database import AsyncSessionLocal
from app.services import audit_service
from tests.conftest import HDR, signed_in


@pytest.fixture
def five_per_page(monkeypatch):
    monkeypatch.setenv("KJS__AUDIT__PAGE_SIZE", "5")
    ini.reload_now()
    yield
    monkeypatch.undo()
    ini.reload_now()


async def _log(n: int):
    async with AsyncSessionLocal() as db:
        for i in range(n):
            audit_service.record(db, actor=None, action="test.row", entity_type="test", entity_id=i)
        await db.commit()


def test_default_page_size_is_ten():
    assert AuditIni().page_size == 10  # the built-in default, whatever config/audit.ini says today


async def test_pages_are_newest_first_and_sized_by_config(client, five_per_page):
    await signed_in(client, "a@kjsindia.com", permissions=["audit.view"])  # signing in may log a row too
    await _log(12)
    first = (await client.get("/api/v1/admin/audit/page", headers=HDR)).json()
    total = first["total"]
    assert total >= 12 and first["page_size"] == 5 and first["page"] == 1
    assert len(first["rows"]) == 5
    ids = [r["id"] for r in first["rows"]]
    assert ids == sorted(ids, reverse=True)

    second = (await client.get("/api/v1/admin/audit/page?page=2", headers=HDR)).json()
    assert second["rows"][0]["id"] < ids[-1]  # carries on where page 1 stopped, no repeats

    last_page = -(-total // 5)
    last = (await client.get(f"/api/v1/admin/audit/page?page={last_page}", headers=HDR)).json()
    assert 1 <= len(last["rows"]) <= 5
    past = (await client.get(f"/api/v1/admin/audit/page?page={last_page + 1}", headers=HDR)).json()
    assert past["rows"] == [] and past["total"] == total


async def test_page_zero_is_refused(client):
    await signed_in(client, "a@kjsindia.com", permissions=["audit.view"])
    r = await client.get("/api/v1/admin/audit/page?page=0", headers=HDR)
    assert r.status_code == 422
