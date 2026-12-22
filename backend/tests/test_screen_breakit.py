"""Office TV screen: break-it tests across all its steps (wrong user, wrong input, races, switched off, stale).
Each test tries something that must fail, or a corner a normal test would not reach."""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.main import app
from app.models.screen import ScreenDevice
from app.models.user import User
from app.services import screen_data, screen_device_service
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person

P = "/api/v1/screen"


@pytest.fixture(autouse=True)
def screen_on(monkeypatch):
    for area in ("SCREEN", "TICKETS", "ATTENDANCE", "MONITORING"):
        monkeypatch.setenv(f"KJS__MODULES__{area}", "on")
    ini.reload_now()
    screen_data.clear_cache()
    yield
    for area in ("SCREEN", "TICKETS", "ATTENDANCE", "MONITORING", "BREAKS", "MEETINGS", "PEOPLE", "BATCHES"):
        monkeypatch.delenv(f"KJS__MODULES__{area}", raising=False)
    ini.reload_now()


@pytest.fixture
async def tv():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _super(client):
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")


async def _connect(client, tv, name="TV") -> int:
    code = (await tv.post(f"{P}/pair/start", headers=HDR)).json()["code"]
    r = await client.post(f"{P}/devices", json={"code": code, "name": name}, headers=HDR)
    assert r.status_code == 200, r.text
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}
    assert (await tv.get(f"{P}/today")).status_code == 200
    return r.json()["id"]


# ---------- A TV's key can never change anything ----------


async def test_a_tv_key_cannot_save_anything(client, tv):
    await _super(client)
    did = await _connect(client, tv)
    s = (await client.get(f"{P}/settings")).json()
    assert (await tv.put(f"{P}/settings", json=s, headers=HDR)).status_code == 401
    body = {"people": []}
    assert (await tv.put(f"{P}/people", json=body, headers=HDR)).status_code == 401
    assert (
        await tv.post(f"{P}/devices", json={"code": "AAAAAA", "name": "x"}, headers=HDR)
    ).status_code == 401
    assert (
        await tv.post(f"{P}/devices/{did}/off", headers=HDR)
    ).status_code == 401  # it can't even switch itself off
    assert (await client.get(f"{P}/settings")).json()["version"] == s["version"]


# ---------- Wrong input ----------


@pytest.mark.parametrize("after", ["-1", "abc", "1.5", str(2**31), "99999999999999999999"])
async def test_a_bad_popup_cursor_is_refused(client, after):
    await _super(client)
    assert (await client.get(f"{P}/popups", params={"after": after})).status_code == 422


@pytest.mark.parametrize("device_id", ["0", "-3", "abc", str(2**31)])
async def test_a_bad_device_id_is_refused(client, device_id):
    await _super(client)
    assert (await client.post(f"{P}/devices/{device_id}/off", headers=HDR)).status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"code": "", "name": "TV"},
        {"code": "A" * 21, "name": "TV"},  # longer than any code
        {"code": "ABC123", "name": "x" * 201},  # longer than the shape allows
        {"code": "ABC123"},  # no name
        {"code": 123456, "name": "TV"},  # a number, not text
        {"code": "ABC123", "name": "TV", "extra": 1},  # unknown key
    ],
)
async def test_bad_connect_bodies_are_refused_and_never_connect(client, tv, body):
    await _super(client)
    await tv.post(f"{P}/pair/start", headers=HDR)
    assert (await client.post(f"{P}/devices", json=body, headers=HDR)).status_code in (404, 422)
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(ScreenDevice)) == 0


async def test_a_name_just_too_long_is_refused_by_the_rule(client, tv):
    await _super(client)
    code = (await tv.post(f"{P}/pair/start", headers=HDR)).json()["code"]
    r = await client.post(f"{P}/devices", json={"code": code, "name": "x" * 61}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "bad_name"
    r = await client.post(f"{P}/devices", json={"code": code, "name": "Sales floor\x00"}, headers=HDR)
    assert r.status_code == 200 and r.json()["name"] == "Sales floor"  # a NUL is taken out, never stored


@pytest.mark.parametrize(
    "change",
    [{"version": 1.0}, {"version": 0}, {"version": None}, {"pages": None}, {"targets": {}}, {"panel": []}],
)
async def test_bad_settings_shapes_are_refused(client, change):
    await _super(client)
    s = (await client.get(f"{P}/settings")).json()
    assert (await client.put(f"{P}/settings", json=s | change, headers=HDR)).status_code == 422


async def test_a_settings_save_without_the_header_is_refused(client):
    await _super(client)
    s = (await client.get(f"{P}/settings")).json()
    assert (await client.put(f"{P}/settings", json=s)).status_code == 403  # CSRF guard


# ---------- Races ----------


async def test_two_super_admins_entering_one_code_at_once_connect_one_tv(tv):
    await person("tech@kjsindia.com", "Super admin")
    code = (await tv.post(f"{P}/pair/start", headers=HDR)).json()["code"]

    async def activate(name: str):
        async with AsyncSessionLocal() as db:
            sup = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
            try:
                return await screen_device_service.activate(db, sup, code, name)
            except AppError as e:
                return e.status_code

    got = await asyncio.gather(activate("One"), activate("Two"))
    assert sorted(isinstance(g, dict) for g in got) == [
        False,
        True,
    ]  # one connects, the other is told it's used
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(ScreenDevice)) == 1


# ---------- Stale: switched off, then connected again ----------


async def test_a_tv_switched_off_can_connect_again_with_a_new_code(client, tv):
    await _super(client)
    first = await _connect(client, tv, "Sales floor")
    await client.post(f"{P}/devices/{first}/off", headers=HDR)
    assert (await tv.get(f"{P}/today")).status_code == 401
    second = await _connect(client, tv, "Sales floor")  # the same browser, a new code
    assert second != first
    devices = (await client.get(f"{P}/devices")).json()
    assert [d["switched_off_at"] is None for d in devices] == [True, False]  # the live one first


async def test_an_old_key_kept_somewhere_else_stops_with_the_switch_off(client, tv):
    await _super(client)
    did = await _connect(client, tv)
    key = tv.cookies.get(screen_device_service.DEVICE_COOKIE)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as copy:
        copy.cookies.set(screen_device_service.DEVICE_COOKIE, key, path="/api/v1/screen")
        assert (await copy.get(f"{P}/today")).status_code == 200  # a copied key works like the TV ...
        await client.post(f"{P}/devices/{did}/off", headers=HDR)
        assert (await copy.get(f"{P}/today")).status_code == 401  # ... and stops with it


# ---------- People who left, parts switched off ----------


async def test_someone_who_left_is_never_on_the_tv(client):
    await _super(client)
    gone = await make_user("gone@kjsindia.com")
    async with AsyncSessionLocal() as db:
        (await db.get(User, gone.id)).status = "disabled"
        await db.commit()
    w = (await client.get(f"{P}/working")).json()
    assert all(p["id"] != gone.id for p in w["people"])
    assert all(p["id"] != gone.id for p in (await client.get(f"{P}/people")).json()["people"])


async def test_attendance_off_shows_everyone_offline_never_an_error(client, monkeypatch):
    await _super(client)
    for area in ("ATTENDANCE", "BREAKS", "MEETINGS", "MONITORING", "PEOPLE", "BATCHES", "LEAVE"):
        monkeypatch.setenv(f"KJS__MODULES__{area}", "off")
    ini.reload_now()
    assert ini.cfg().modules.attendance == "off"
    r = await client.get(f"{P}/working")
    assert r.status_code == 200 and {p["status"] for p in r.json()["people"]} == {"offline"}
    assert (await client.get(f"{P}/today")).json()["people"] is None


async def test_every_popup_kind_off_sends_nothing(client):
    await _super(client)
    s = (await client.get(f"{P}/settings")).json()
    s["popups"] = {"pc_locked": False, "p1": False, "site_down": False}
    assert (await client.put(f"{P}/settings", json=s, headers=HDR)).status_code == 200
    from tests.helpers.tickets_list import raise_

    await raise_(client, severity="Critical")
    assert (await client.get(f"{P}/popups", params={"after": 0})).json()["popups"] == []


async def test_a_tv_key_does_nothing_while_the_screen_is_off(client, tv, monkeypatch):
    await _super(client)
    await _connect(client, tv)
    monkeypatch.setenv("KJS__MODULES__SCREEN", "off")
    ini.reload_now()
    for page in ("config", "today", "sales", "support", "working", "popups"):
        assert (await tv.get(f"{P}/{page}")).status_code == 404, page
    monkeypatch.setenv("KJS__MODULES__SCREEN", "on")
    ini.reload_now()
    assert (await tv.get(f"{P}/today")).status_code == 200  # back on: the same TV works again, no new code
