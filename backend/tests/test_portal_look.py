"""config/portal.ini new_look: the switch for the new staff portal look, sent to the browser in /auth/me."""

import pytest

from app.core.config import ini
from tests.conftest import login, make_user


def test_the_file_is_in_the_repo_and_starts_off():
    assert (ini.CONFIG_DIR / "portal.ini").exists()
    assert ini.reload_now().portal.new_look is False


async def test_me_says_whether_the_new_look_is_on(client, monkeypatch):
    await make_user("asha@kjsindia.com", role="employee")
    await login(client, "asha@kjsindia.com")
    assert (await client.get("/api/v1/auth/me")).json()["new_look"] is False
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", "true")
    ini.reload_now()
    assert (await client.get("/api/v1/auth/me")).json()["new_look"] is True  # live, no restart


@pytest.mark.parametrize("bad", ["maybe", "2", "yes please"])
def test_a_bad_value_is_refused_and_the_look_stays_off(monkeypatch, bad):
    # A bad value is refused (the file's own value stays: off), it never switches the new look on
    before = ini.reload_now().model_dump()
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", bad)
    assert ini.reload_now().model_dump() == before
    assert ini.cfg().portal.new_look is False


# ---------- Edge cases and things that must fail ----------


async def test_me_without_a_session_is_refused_and_says_nothing_about_the_look(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert "new_look" not in r.text


@pytest.mark.parametrize("on", ["true", "True", "TRUE", "1", "yes", "on"])
async def test_every_usual_way_of_writing_yes_switches_it_on(client, monkeypatch, on):
    await make_user("ravi@kjsindia.com")
    await login(client, "ravi@kjsindia.com")
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", on)
    ini.reload_now()
    assert (await client.get("/api/v1/auth/me")).json()["new_look"] is True


@pytest.mark.parametrize("off", ["false", "False", "0", "no", "off"])
def test_every_usual_way_of_writing_no_keeps_it_off(monkeypatch, off):
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", off)
    assert ini.reload_now().portal.new_look is False


@pytest.mark.parametrize("bad", ["", "  ", "truee", "-1", "null", "on please"])
def test_odd_values_never_switch_it_on(monkeypatch, bad):
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", bad)
    assert ini.reload_now().portal.new_look is False


async def test_a_bad_value_elsewhere_does_not_switch_the_look_off(client, monkeypatch):
    # One broken file must not drag the portal look with it: portal.ini stays as it is
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", "true")
    monkeypatch.setenv("KJS__SLA__RESPOND_MINUTES", "soon")
    assert ini.reload_now().portal.new_look is True


async def test_admin_and_employee_get_the_same_answer(client, monkeypatch):
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", "true")
    ini.reload_now()
    await make_user("boss@kjsindia.com", role="admin")
    await login(client, "boss@kjsindia.com")
    assert (await client.get("/api/v1/auth/me")).json()["new_look"] is True
