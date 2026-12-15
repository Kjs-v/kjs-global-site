"""Office TV screen, step 1: config/screen.ini, the `screen` switch, the screen.manage permission and the settings
the super admin saves in Super admin > Manage dashboard (allowed, forbidden and break-it cases)."""

import pytest
from sqlalchemy import func, select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.core.permissions import ADMIN_BASE, PERMISSIONS, effective_permissions
from app.models.audit import AuditLog
from app.models.screen import ScreenSettings
from app.models.user import User
from app.services import role_service, screen_settings_service
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person

S = "/api/v1/screen/settings"


@pytest.fixture(autouse=True)
def screen_on(monkeypatch):
    monkeypatch.setenv("KJS__MODULES__SCREEN", "on")
    ini.reload_now()
    yield
    monkeypatch.delenv("KJS__MODULES__SCREEN", raising=False)
    ini.reload_now()


async def _super(client):
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")


def _body(settings: dict, **change) -> dict:
    return {k: v for k, v in settings.items()} | change


# ---------- Who may ----------


async def test_must_be_logged_in(client):
    assert (await client.get(S)).status_code == 401


async def test_staff_and_admins_are_refused(client):
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        assert (await client.get(S)).status_code == 403, who
        r = await client.put(S, json=_body(screen_settings_service.STARTING, version=1), headers=HDR)
        assert r.status_code == 403, who


def test_only_the_super_admin_has_screen_manage():
    assert "screen.manage" in PERMISSIONS
    assert "screen.manage" not in ADMIN_BASE
    assert "screen.manage" not in effective_permissions("admin")  # an admin from before roles


async def test_the_super_admin_role_has_it_and_admin_does_not():
    await person("tech@kjsindia.com", "Super admin")
    await person("admin@kjsindia.com", "Admin")
    async with AsyncSessionLocal() as db:
        sup = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
        adm = await db.scalar(select(User).where(User.email == "admin@kjsindia.com"))
        assert "screen.manage" in effective_permissions(sup)
        assert "screen.manage" not in effective_permissions(adm)


async def test_never_given_as_a_personal_extra():
    await person("tech@kjsindia.com", "Super admin")
    async with AsyncSessionLocal() as db:
        sup = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
        with pytest.raises(AppError) as e:
            role_service.check_can_give(sup, ["screen.manage"], extras=True)
    assert e.value.status_code == 403


async def test_switch_off_hides_it_even_from_the_super_admin(client, monkeypatch):
    await _super(client)
    monkeypatch.setenv("KJS__MODULES__SCREEN", "off")
    ini.reload_now()
    r = await client.get(S)
    assert r.status_code == 404 and r.json()["code"] == "module_off"


# ---------- Reading and saving ----------


async def test_the_super_admin_reads_the_starting_settings_once_made(client):
    await _super(client)
    for _ in range(3):
        r = await client.get(S)
        assert r.status_code == 200, r.text
    s = r.json()
    assert s["version"] == 1 and s["rotate_seconds"] == 25 and s["popup_seconds"] == 5
    assert s["pages"] == {"today": True, "sales": True, "support": True}
    assert s["targets"]["leads_month"] == 250
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(ScreenSettings)) == 1


async def test_a_save_is_kept_counted_and_audited(client):
    await _super(client)
    s = (await client.get(S)).json()
    body = _body(s, rotate_seconds=40, popups=s["popups"] | {"pc_locked": False})
    body["targets"] = s["targets"] | {"leads_month": 300}
    r = await client.put(S, json=body, headers=HDR)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["version"] == 2 and out["rotate_seconds"] == 40 and out["popups"]["pc_locked"] is False
    assert (await client.get(S)).json()["targets"]["leads_month"] == 300
    async with AsyncSessionLocal() as db:
        log = (await db.scalars(select(AuditLog).where(AuditLog.action == "screen_settings.update"))).one()
        assert log.before["rotate_seconds"] == 25 and log.after["rotate_seconds"] == 40


async def test_a_stale_save_is_refused(client):
    await _super(client)
    s = (await client.get(S)).json()
    assert (await client.put(S, json=_body(s, rotate_seconds=15), headers=HDR)).status_code == 200
    r = await client.put(S, json=_body(s, rotate_seconds=60), headers=HDR)  # still version 1
    assert r.status_code == 409 and r.json()["code"] == "settings_changed"
    assert (await client.get(S)).json()["rotate_seconds"] == 15


async def test_every_page_off_is_refused(client):
    await _super(client)
    s = (await client.get(S)).json()
    r = await client.put(
        S, json=_body(s, pages={"today": False, "sales": False, "support": False}), headers=HDR
    )
    assert r.status_code == 422 and r.json()["code"] == "bad_settings"


@pytest.mark.parametrize(
    "change",
    [
        {"rotate_seconds": 5},  # too fast to read
        {"rotate_seconds": 301},
        {"rotate_seconds": "25"},  # text is not a number
        {"rotate_seconds": True},  # true is not 1
        {"popup_seconds": 0},
        {"popup_seconds": 31},
        {"pages": {"today": 1, "sales": True, "support": True}},  # 1 is not true
        {"pages": {"today": True, "sales": True}},  # a page missing
        {"popups": {"pc_locked": True, "p1": True, "site_down": True, "other": True}},  # unknown kind
        {"surprise": 1},  # unknown key
    ],
)
async def test_a_bad_value_is_refused_and_nothing_changes(client, change):
    await _super(client)
    s = (await client.get(S)).json()
    r = await client.put(S, json=_body(s, **change), headers=HDR)
    assert r.status_code == 422, change
    assert (await client.get(S)).json()["version"] == 1


@pytest.mark.parametrize(
    "target",
    [{"leads_month": -1}, {"leads_month": 100_001}, {"reply_on_time": 0}, {"solved_on_time": 101}],
)
async def test_a_target_out_of_range_is_refused(client, target):
    await _super(client)
    s = (await client.get(S)).json()
    r = await client.put(S, json=_body(s, targets=s["targets"] | target), headers=HDR)
    assert r.status_code == 422, target


async def test_a_target_of_0_means_no_target_line(client):
    await _super(client)
    s = (await client.get(S)).json()
    r = await client.put(S, json=_body(s, targets=s["targets"] | {"leads_month": 0}), headers=HDR)
    assert r.status_code == 200 and r.json()["targets"]["leads_month"] == 0


async def test_a_hand_edited_row_reads_safely():
    async with AsyncSessionLocal() as db:
        data = {"pages": {"today": False, "sales": False, "support": False}, "rotate_seconds": "fast"}
        db.add(ScreenSettings(id=1, data=data | {"targets": {"leads_month": True}, "popups": []}, version=4))
        await db.commit()
        s = await screen_settings_service.get_settings(db)
    assert s["version"] == 4
    assert any(s["pages"].values())  # never a blank TV
    assert s["rotate_seconds"] == 25 and s["targets"]["leads_month"] == 250  # wrong kinds: the starting value
    assert s["popups"] == screen_settings_service.STARTING["popups"]


async def test_the_starting_values_are_never_changed_by_a_caller():
    async with AsyncSessionLocal() as db:
        s = await screen_settings_service.get_settings(db)
        s["pages"]["today"] = False
        s2 = await screen_settings_service.get_settings(db)
    assert s2["pages"]["today"] is True and screen_settings_service.STARTING["pages"]["today"] is True


# ---------- config/screen.ini and the switch ----------


def test_screen_ini_values_and_a_bad_value_is_refused(monkeypatch):
    c = ini.reload_now().screen
    assert c.refresh_seconds == 30 and c.site_down_after == 2 and c.night_from == "21:00"
    monkeypatch.setenv("KJS__SCREEN__REFRESH_SECONDS", "1")  # below the allowed 10
    assert ini.reload_now().screen.refresh_seconds == 30  # refused: the last good value stays
    monkeypatch.setenv("KJS__SCREEN__REFRESH_SECONDS", "30")
    monkeypatch.setenv("KJS__SCREEN__NIGHT_FROM", "9pm")
    assert ini.reload_now().screen.night_from == "21:00"
    monkeypatch.setenv("KJS__SCREEN__NIGHT_FROM", "21:00")
    monkeypatch.setenv("KJS__SCREEN__WEBSITE_URL", "www.kjsindia.com")  # no http(s)://
    assert ini.reload_now().screen.website_url == "https://www.kjsindia.com/"
    monkeypatch.delenv("KJS__SCREEN__REFRESH_SECONDS")
    monkeypatch.delenv("KJS__SCREEN__NIGHT_FROM")
    monkeypatch.delenv("KJS__SCREEN__WEBSITE_URL")
    ini.reload_now()


def test_the_screen_pages_belong_to_the_area():
    from app.core.modules import area_of_link

    assert area_of_link("/screen") == "screen" and area_of_link("/admin/screen") == "screen"
    assert area_of_link("/screenshots") is None  # only the page itself, not a look-alike start


async def test_two_saves_at_once_the_second_is_refused():
    """Both read version 1; the second waits on the row lock and must then see version 2 (not its cached copy)."""
    import asyncio

    await person("tech@kjsindia.com", "Super admin")
    async with AsyncSessionLocal() as db:
        await screen_settings_service.get_settings(db)
        await db.commit()
    start = screen_settings_service._filled(None)

    both_read = asyncio.Barrier(2)

    async def save(seconds: int):
        async with AsyncSessionLocal() as db:
            sup = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
            await screen_settings_service.get_row(db)  # the row is now cached in this session at version 1
            await both_read.wait()  # neither saves before both have read
            try:
                return await screen_settings_service.save_settings(
                    db, sup, start | {"rotate_seconds": seconds}, 1
                )
            except AppError as e:
                return e.status_code

    results = await asyncio.gather(save(15), save(60))
    assert sorted(r if isinstance(r, int) else 200 for r in results) == [200, 409]
    async with AsyncSessionLocal() as db:
        assert (await screen_settings_service.get_settings(db))["version"] == 2
