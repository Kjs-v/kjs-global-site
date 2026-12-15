"""config/portal.ini draft_hours: how long a half-filled portal form is kept in the browser, sent in /auth/me."""

import pytest

from app.core.config import ini, ini_models
from tests.conftest import signed_in


def test_the_code_default_is_8_hours():
    assert ini_models.PortalIni().draft_hours == 8


async def test_me_sends_the_draft_hours_and_a_change_applies_live(client, monkeypatch):
    await signed_in(client, "asha@kjsindia.com", role="employee")
    monkeypatch.setenv("KJS__PORTAL__DRAFT_HOURS", "8")
    ini.reload_now()
    assert (await client.get("/api/v1/auth/me")).json()["draft_hours"] == 8
    monkeypatch.setenv("KJS__PORTAL__DRAFT_HOURS", "24")
    ini.reload_now()
    assert (await client.get("/api/v1/auth/me")).json()["draft_hours"] == 24  # no restart


@pytest.mark.parametrize("edge", ["1", "72"])
def test_the_ends_of_the_range_are_allowed(monkeypatch, edge):
    monkeypatch.setenv("KJS__PORTAL__DRAFT_HOURS", edge)
    assert ini.reload_now().portal.draft_hours == int(edge)


# ---------- Edge cases and things that must fail ----------


@pytest.mark.parametrize("bad", ["0", "-1", "73", "8.5", "eight", ""])
def test_a_bad_value_is_refused_and_the_last_good_one_stays(monkeypatch, bad):
    before = ini.reload_now().portal.draft_hours
    monkeypatch.setenv("KJS__PORTAL__DRAFT_HOURS", bad)
    assert ini.reload_now().portal.draft_hours == before


async def test_me_without_a_session_says_nothing_about_drafts(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert "draft_hours" not in r.text
