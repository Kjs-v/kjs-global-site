"""The title under the number in the ticket list (config/tickets.ini list_title_width, list_title_lines): sent to
the portal with /auth/me, live, and refused when out of range (the last good values stay)."""

import pytest

from app.core.config import ini, ini_models
from tests.conftest import login, make_user


def _set(monkeypatch, key: str, value) -> ini_models.Config:
    monkeypatch.setenv(f"KJS__TICKETS__{key.upper()}", str(value))
    return ini.reload_now()


async def test_me_sends_the_title_limits_and_they_apply_live(client, monkeypatch):
    await make_user("e@kjsindia.com")
    lim = (await login(client, "e@kjsindia.com")).json()["limits"]
    assert (lim["ticket_list_title_width"], lim["ticket_list_title_lines"]) == (280, 1)
    _set(monkeypatch, "list_title_width", 400)
    _set(monkeypatch, "list_title_lines", 2)
    lim = (await client.get("/api/v1/auth/me")).json()["limits"]
    assert (lim["ticket_list_title_width"], lim["ticket_list_title_lines"]) == (400, 2)


@pytest.mark.parametrize(
    "key, good",
    [("list_title_width", 150), ("list_title_width", 600), ("list_title_lines", 1), ("list_title_lines", 3)],
)
def test_the_edges_are_allowed(monkeypatch, key, good):
    assert getattr(_set(monkeypatch, key, good).tickets, key) == good


@pytest.mark.parametrize(
    "key, bad",
    [
        ("list_title_width", 149),  # too narrow
        ("list_title_width", 601),  # too wide
        ("list_title_lines", 0),  # no line at all
        ("list_title_lines", 4),  # too tall
        ("list_title_width", "wide"),
        ("list_title_lines", "1.5"),
        ("list_title_lines", ""),
    ],
)
def test_a_value_out_of_range_is_refused(monkeypatch, key, bad):
    before = ini.reload_now().model_dump()
    _set(monkeypatch, key, bad)
    assert ini.cfg().model_dump() == before  # the last good values stay
