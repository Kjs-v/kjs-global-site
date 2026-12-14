"""config/portal.ini new_look: the switch for the new staff portal look, sent to the browser in /auth/me."""

import pytest

from app.core.config import ini, ini_models
from tests.conftest import login, make_user


def test_the_file_is_in_the_repo_and_the_code_default_is_off():
    # The file's own value can be true or false (it is the live switch); tests never depend on it.
    # A missing line falls back to the code default, which is off.
    assert (ini.CONFIG_DIR / "portal.ini").exists()
    assert ini_models.PortalIni().new_look is False


async def test_me_says_whether_the_new_look_is_on(client, monkeypatch):
    await make_user("asha@kjsindia.com", role="employee")
    await login(client, "asha@kjsindia.com")
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", "false")
    ini.reload_now()
    assert (await client.get("/api/v1/auth/me")).json()["new_look"] is False
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", "true")
    ini.reload_now()
    assert (await client.get("/api/v1/auth/me")).json()["new_look"] is True  # live, no restart


@pytest.mark.parametrize("bad", ["maybe", "2", "yes please"])
def test_a_bad_value_is_refused_and_the_files_value_stays(monkeypatch, bad):
    # A bad value is refused: the file's own value stays (whatever it is), the bad one is never used
    before = ini.reload_now().model_dump()
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", bad)
    assert ini.reload_now().model_dump() == before
    assert ini.cfg().portal.new_look is before["portal"]["new_look"]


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
    assert "portal" not in ini.REFUSED  # read as "off", not refused


@pytest.mark.parametrize("bad", ["", "  ", "truee", "-1", "null", "on please"])
def test_odd_values_are_refused_and_never_change_it(monkeypatch, bad):
    file_value = ini.reload_now().portal.new_look
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", bad)
    assert ini.reload_now().portal.new_look is file_value
    assert "portal" in ini.REFUSED  # refused (and logged), not quietly read as "on" or "off"


def test_a_bad_value_elsewhere_does_not_switch_the_look_off(monkeypatch):
    # One broken file must not drag the portal look with it: portal.ini stays as it is
    before = ini.reload_now().leads.hub_page_size
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", "true")
    monkeypatch.setenv("KJS__LEADS__HUB_PAGE_SIZE", "soon")
    c = ini.reload_now()
    assert c.portal.new_look is True
    assert c.leads.hub_page_size == before and "leads" in ini.REFUSED and "portal" not in ini.REFUSED


async def test_admin_and_employee_get_the_same_answer(client, monkeypatch):
    monkeypatch.setenv("KJS__PORTAL__NEW_LOOK", "true")
    ini.reload_now()
    for email, role in (("boss@kjsindia.com", "admin"), ("asha@kjsindia.com", "employee")):
        await make_user(email, role=role)
        await login(client, email)
        assert (await client.get("/api/v1/auth/me")).json()["new_look"] is True, role
