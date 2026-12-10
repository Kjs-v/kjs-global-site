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
