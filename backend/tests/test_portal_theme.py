"""The portal's light / dark theme: saved on each person's account (users.theme), switched on by
config/portal.ini theme_toggle, sent to the browser in /auth/me."""

import pytest
from sqlalchemy import text

from app.core.config import ini, ini_models
from app.core.database import engine
from tests.conftest import HDR, login, make_user


async def _me(client):
    return (await client.get("/api/v1/auth/me")).json()


def test_the_code_default_is_off():
    # A missing line falls back to off: a broken file never shows a switch nobody planned
    assert ini_models.PortalIni().theme_toggle is False


async def test_everyone_starts_on_light(client):
    await make_user("asha@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    assert (await _me(client))["theme"] == "light"
    assert (await client.get("/api/v1/auth/profile")).json()["theme"] == "light"


async def test_i_can_pick_dark_and_back_and_it_is_kept_on_my_account(client):
    await make_user("asha@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    r = await client.patch("/api/v1/auth/profile", json={"theme": "dark"}, headers=HDR)
    assert r.status_code == 200 and r.json()["theme"] == "dark"
    assert (await _me(client))["theme"] == "dark"
    # Another browser (a new login) gets the same choice: it is on the account, not in the browser
    await login(client, "asha@kjsindia.com")
    assert (await _me(client))["theme"] == "dark"
    await client.patch("/api/v1/auth/profile", json={"theme": "light"}, headers=HDR)
    assert (await _me(client))["theme"] == "light"


async def test_saving_the_theme_leaves_my_other_details_alone(client):
    await make_user("asha@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    before = (await client.get("/api/v1/auth/profile")).json()
    after = (await client.patch("/api/v1/auth/profile", json={"theme": "dark"}, headers=HDR)).json()
    assert {**before, "theme": "dark"} == after


async def test_my_choice_is_mine_only(client):
    await make_user("asha@kjsindia.com")
    await make_user("ravi@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    await client.patch("/api/v1/auth/profile", json={"theme": "dark"}, headers=HDR)
    await login(client, "ravi@kjsindia.com")
    assert (await _me(client))["theme"] == "light"


async def test_me_says_whether_the_switch_is_on_live(client, monkeypatch):
    await make_user("asha@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    monkeypatch.setenv("KJS__PORTAL__THEME_TOGGLE", "false")
    ini.reload_now()
    assert (await _me(client))["theme_toggle"] is False
    monkeypatch.setenv("KJS__PORTAL__THEME_TOGGLE", "true")
    ini.reload_now()
    assert (await _me(client))["theme_toggle"] is True  # live, no restart


async def test_admin_gets_it_too(client):
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "boss@kjsindia.com")
    assert (
        await client.patch("/api/v1/auth/profile", json={"theme": "dark"}, headers=HDR)
    ).status_code == 200
    assert (await _me(client))["theme"] == "dark"


# ---------- Edge cases and things that must fail ----------


async def test_without_a_session_nothing_can_be_read_or_changed(client):
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    r = await client.patch("/api/v1/auth/profile", json={"theme": "dark"}, headers=HDR)
    assert r.status_code == 401


@pytest.mark.parametrize(
    "bad", ["Dark", "DARK", "blue", "", " dark", "dark ", "system", 1, True, ["dark"], {"x": 1}]
)
async def test_anything_but_light_or_dark_is_refused_and_nothing_changes(client, bad):
    await make_user("asha@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    r = await client.patch("/api/v1/auth/profile", json={"theme": bad}, headers=HDR)
    assert r.status_code == 422
    assert (await _me(client))["theme"] == "light"


async def test_null_means_leave_it_as_it_is(client):
    await make_user("asha@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    await client.patch("/api/v1/auth/profile", json={"theme": "dark"}, headers=HDR)
    r = await client.patch("/api/v1/auth/profile", json={"theme": None}, headers=HDR)
    assert r.status_code == 200 and r.json()["theme"] == "dark"


async def test_the_database_refuses_an_unknown_theme_too(client):
    await make_user("asha@kjsindia.com")
    with pytest.raises(Exception, match="ck_users_theme"):
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE users SET theme = 'purple'"))


async def test_the_change_is_in_the_audit_log(client):
    await make_user("asha@kjsindia.com")
    await login(client, "asha@kjsindia.com")
    await client.patch("/api/v1/auth/profile", json={"theme": "dark"}, headers=HDR)
    async with engine.begin() as conn:
        row = (
            await conn.execute(text("SELECT before, after FROM audit_log WHERE action = 'user.profile'"))
        ).one()
    assert row.before == {"theme": "light"} and row.after == {"theme": "dark"}
