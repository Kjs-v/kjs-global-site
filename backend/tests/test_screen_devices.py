"""Office TV screen, step 3: connecting a TV with a pairing code, its own key, and switching it off (the flow, and
every way it must refuse)."""

from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.core.config import ini
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.main import app
from app.models.audit import AuditLog
from app.models.screen import ScreenDevice, ScreenPairing
from app.services import screen_data, screen_device_service
from tests.conftest import HDR, login, make_user
from tests.helpers.tickets_foundation import person

P = "/api/v1/screen"


@pytest.fixture(autouse=True)
def screen_on(monkeypatch):
    monkeypatch.setenv("KJS__MODULES__SCREEN", "admin")  # admin: the TV (no account) still works
    ini.reload_now()
    screen_data.clear_cache()
    yield
    monkeypatch.delenv("KJS__MODULES__SCREEN", raising=False)
    ini.reload_now()


@pytest.fixture
async def tv():
    """A second browser: the TV, never logged in."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def _super(client):
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")


async def _code(tv) -> str:
    r = await tv.post(f"{P}/pair/start", headers=HDR)
    assert r.status_code == 200, r.text
    return r.json()["code"]


async def _connect(client, tv, name="Sales floor") -> int:
    """The whole flow: the TV shows a code, the super admin enters it, the TV picks its key up."""
    code = await _code(tv)
    r = await client.post(f"{P}/devices", json={"code": code, "name": name}, headers=HDR)
    assert r.status_code == 200, r.text
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}
    return r.json()["id"]


# ---------- The flow ----------


async def test_a_tv_connects_and_sees_the_numbers_without_an_account(client, tv):
    await _super(client)
    code = await _code(tv)
    assert len(code) == 6 and set(code) <= set(screen_device_service.ALPHABET)
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "waiting"}
    assert (await tv.get(f"{P}/today")).status_code == 401  # not yet
    typed = f"{code[:3].lower()}-{code[3:].lower()}"  # how people type it: small letters, a dash
    r = await client.post(f"{P}/devices", json={"code": typed, "name": "  Sales   floor "}, headers=HDR)
    assert r.status_code == 200 and r.json()["name"] == "Sales floor" and r.json()["connected"] is False
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}
    for page in ("today", "sales", "support", "config"):
        assert (await tv.get(f"{P}/{page}")).status_code == 200, page
    cfg_ = (await tv.get(f"{P}/config")).json()
    assert cfg_["name"] == "Sales floor" and cfg_["rotate_seconds"] == 25 and "targets" not in cfg_
    assert cfg_["timezone"] == "Asia/Kolkata"
    devices = (await client.get(f"{P}/devices")).json()
    assert devices[0]["connected"] is True and devices[0]["last_seen_at"]
    async with AsyncSessionLocal() as db:
        d = await db.scalar(select(ScreenDevice))
        assert len(d.key_hash) == 64  # only the hash is stored
        assert (await db.scalars(select(AuditLog).where(AuditLog.action == "screen_device.connect"))).one()


async def test_the_super_admin_can_try_the_screen_in_their_own_browser(client):
    await _super(client)
    assert (await client.get(f"{P}/today")).status_code == 200
    assert (await client.get(f"{P}/config")).json()["name"] is None


# ---------- The key opens the screen numbers only ----------


async def test_the_tv_key_opens_nothing_else(client, tv):
    await _super(client)
    await _connect(client, tv)
    assert (await tv.get(f"{P}/settings")).status_code == 401  # the Manage dashboard needs the super admin
    assert (await tv.get(f"{P}/devices")).status_code == 401
    assert (await tv.get("/api/v1/auth/me")).status_code == 401
    assert (await tv.get("/api/v1/tickets/settings")).status_code == 401
    key = tv.cookies.get(screen_device_service.DEVICE_COOKIE)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        other.cookies.set("kjs_session", key)  # the key used as a login: refused
        assert (await other.get("/api/v1/auth/me")).status_code == 401


async def test_a_tv_is_not_a_user(client, tv):
    await _super(client)
    await _connect(client, tv)
    t = (await client.get(f"{P}/today")).json()
    assert t["people"]["staff"] == 1  # the super admin only: the TV is never counted as staff


# ---------- Codes: wrong, expired, used, someone else's ----------


async def test_staff_and_admins_cannot_connect_a_tv(client, tv):
    code = await _code(tv)
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        r = await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)
        assert r.status_code in (403, 404), who  # 404: the switch is at admin, staff don't see it
        assert (await client.get(f"{P}/devices")).status_code in (403, 404)
        assert (await client.get(f"{P}/today")).status_code == 401
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "waiting"}


async def test_a_wrong_or_expired_code_is_refused(client, tv):
    await _super(client)
    code = await _code(tv)
    wrong = "".join("A" if c != "A" else "B" for c in code)
    r = await client.post(f"{P}/devices", json={"code": wrong, "name": "TV"}, headers=HDR)
    assert r.status_code == 404 and r.json()["code"] == "wrong_code"
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ScreenPairing).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        )
        await db.commit()
    assert (
        await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)
    ).status_code == 404
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "expired"}


async def test_a_code_is_used_once(client, tv):
    await _super(client)
    code = await _code(tv)
    assert (
        await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)
    ).status_code == 200
    r = await client.post(f"{P}/devices", json={"code": code, "name": "TV 2"}, headers=HDR)
    assert r.status_code == 404  # already used
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}
    assert (await tv.get(f"{P}/today")).status_code == 200  # the TV uses its key
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "expired"}  # no second key after that


async def test_only_the_tv_that_asked_gets_the_key(client, tv):
    await _super(client)
    code = await _code(tv)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as thief:
        await _code(thief)  # a code of its own: its secret is not the TV's
        await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)
        assert (await thief.get(f"{P}/pair/status")).json() == {"status": "waiting"}
        assert (await thief.get(f"{P}/today")).status_code == 401
        thief.cookies.clear()
        assert (await thief.get(f"{P}/pair/status")).json() == {"status": "expired"}  # no secret at all
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}


async def test_guessing_codes_is_blocked(client, tv):
    await _super(client)
    code = await _code(tv)
    for i in range(10):
        r = await client.post(f"{P}/devices", json={"code": f"ZZZZZ{i}", "name": "TV"}, headers=HDR)
        assert r.status_code == 404
    r = await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)
    assert r.status_code == 429  # even the right code waits now


async def test_asking_for_codes_again_and_again_is_blocked(tv):
    for _ in range(10):
        await _code(tv)
    assert (await tv.post(f"{P}/pair/start", headers=HDR)).status_code == 429


async def test_a_new_code_needs_the_request_header(tv):
    assert (await tv.post(f"{P}/pair/start")).status_code == 403


async def test_a_name_is_needed(client, tv):
    await _super(client)
    code = await _code(tv)
    r = await client.post(f"{P}/devices", json={"code": code, "name": "   "}, headers=HDR)
    assert r.status_code == 422 and r.json()["code"] == "bad_name"


# ---------- Switching a TV off ----------


async def test_a_switched_off_tv_is_refused_at_once(client, tv):
    await _super(client)
    device_id = await _connect(client, tv)
    assert (await tv.get(f"{P}/today")).status_code == 200
    r = await client.post(f"{P}/devices/{device_id}/off", headers=HDR)
    assert r.status_code == 200 and r.json()["switched_off_at"]
    r = await tv.get(f"{P}/today")
    assert r.status_code == 401 and r.json()["code"] == "not_connected"  # the TV shows a new code
    assert (await client.post(f"{P}/devices/{device_id}/off", headers=HDR)).status_code == 200  # twice: fine
    assert (await client.post(f"{P}/devices/999/off", headers=HDR)).status_code == 404


async def test_switched_off_before_the_tv_picked_its_key_up(client, tv):
    await _super(client)
    code = await _code(tv)
    d = (await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)).json()
    await client.post(f"{P}/devices/{d['id']}/off", headers=HDR)
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "expired"}
    assert (await tv.get(f"{P}/today")).status_code == 401


async def test_one_tv_switched_off_leaves_the_others(client, tv):
    await _super(client)
    first = await _connect(client, tv, "Sales floor")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as tv2:
        await _connect(client, tv2, "Support room")
        await client.post(f"{P}/devices/{first}/off", headers=HDR)
        assert (await tv2.get(f"{P}/today")).status_code == 200
    assert (await tv.get(f"{P}/today")).status_code == 401


# ---------- The switch ----------


async def test_screen_off_closes_pairing_and_the_tv(client, tv, monkeypatch):
    await _super(client)
    await _connect(client, tv)
    monkeypatch.setenv("KJS__MODULES__SCREEN", "off")
    ini.reload_now()
    assert (await tv.post(f"{P}/pair/start", headers=HDR)).status_code == 404
    assert (await tv.get(f"{P}/pair/status")).status_code == 404
    assert (await tv.get(f"{P}/today")).status_code == 404


# ---------- Review fixes: a lost answer, an old login in the TV's browser, too many codes ----------


async def test_a_lost_answer_can_be_asked_again_and_only_the_new_key_works(client, tv):
    await _super(client)
    code = await _code(tv)
    await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}
    first = tv.cookies.get(screen_device_service.DEVICE_COOKIE)
    assert (await client.get(f"{P}/devices")).json()[0]["connected"] is False  # not used yet: not "connected"
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}  # the first answer was lost
    second = tv.cookies.get(screen_device_service.DEVICE_COOKIE)
    assert first != second
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as old:
        old.cookies.set(screen_device_service.DEVICE_COOKIE, first, path="/api/v1/screen")
        assert (await old.get(f"{P}/today")).status_code == 401  # the earlier key stopped working
    assert (await tv.get(f"{P}/today")).status_code == 200
    assert (await client.get(f"{P}/devices")).json()[0]["connected"] is True


async def test_asking_again_after_a_while_is_refused(client, tv):
    await _super(client)
    code = await _code(tv)
    await client.post(f"{P}/devices", json={"code": code, "name": "TV"}, headers=HDR)
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "ready"}
    async with AsyncSessionLocal() as db:
        late = datetime.now(timezone.utc) - screen_device_service.REPEAT - timedelta(seconds=1)
        await db.execute(update(ScreenPairing).values(picked_up_at=late))
        await db.commit()
    assert (await tv.get(f"{P}/pair/status")).json() == {"status": "expired"}


@pytest.mark.parametrize("who", ["ended", "staff"])
async def test_a_tv_with_another_login_in_its_browser_still_gets_a_code(tv, who):
    if who == "staff":
        await make_user("e@kjsindia.com")
        await login(tv, "e@kjsindia.com")
    else:
        tv.cookies.set("kjs_session", "an-old-login-that-ended")
    r = await tv.get(f"{P}/today")
    assert r.status_code == 401 and r.json()["code"] == "not_connected"


async def test_too_many_waiting_codes_from_anywhere_are_refused(monkeypatch):
    monkeypatch.setattr(screen_device_service, "LIVE_MAX", 3)
    async with AsyncSessionLocal() as db:
        for i in range(3):
            await screen_device_service.start(db, f"network-{i}")
        with pytest.raises(AppError) as e:
            await screen_device_service.start(db, "network-new")
    assert e.value.status_code == 429


async def test_no_network_address_still_counts():
    async with AsyncSessionLocal() as db:
        for _ in range(10):
            await screen_device_service.start(db, None)
        with pytest.raises(AppError):
            await screen_device_service.start(db, None)
