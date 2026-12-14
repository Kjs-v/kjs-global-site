"""People, step 6: edge cases that try to break the Employees window (odd ids and bodies, removed or unapproved
people, deep moves, the tick and the window seen by someone with only people.manage)."""

from datetime import datetime, timezone

import pytest

from tests.conftest import HDR, login
from tests.helpers.people import AFTER, by_id, edit, seen_by
from tests.helpers.people_manage import ADMIN, DIVYA, POOJA, emp, get, team

URL = "/api/v1/people"


# ---------- Bodies and ids the screen never sends ----------


@pytest.mark.parametrize(
    "body",
    [
        {"manager_id": "abc"},
        {"manager_id": 1.5},
        {"department": 5},
        {"department": "x" * 81},
        {"department": None, "manager_id": None},  # a non-admin can't be the top
    ],
)
async def test_odd_bodies_are_refused_cleanly(client, body):
    ids = await team()
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['ravi']}", headers=HDR, json=body)
    assert r.status_code == 422, r.text
    u = await get(ids["ravi"])
    assert (u.branch, u.reporting_to) == ("", None)  # nothing half-saved


@pytest.mark.parametrize(
    "path,method",
    [
        ("/999999", "patch"),
        ("/999999/access", "put"),
        ("/999999/remove", "post"),
        ("/999999/restore", "post"),
        ("/0", "patch"),
        ("/-1", "patch"),
    ],
)
async def test_someone_who_does_not_exist_is_a_404(client, path, method):
    await team()
    await login(client, ADMIN)
    body = {"allowed": True} if path.endswith("access") else {"department": "HR"}
    r = await client.request(
        method.upper(), f"{URL}{path}", headers=HDR, json=None if method == "post" else body
    )
    assert r.status_code == 404, r.text


async def test_a_manager_who_does_not_exist_is_refused_not_a_crash(client):
    ids = await team()
    await login(client, ADMIN)
    r = await client.patch(
        f"{URL}/{ids['ravi']}", headers=HDR, json={"department": "HR", "manager_id": 999999}
    )
    assert r.status_code == 422 and r.json()["code"] == "bad_manager", r.text


# ---------- Removed, unapproved, waiting people ----------


async def test_nobody_is_placed_under_a_removed_or_waiting_person(client):
    ids = await team()
    gone = await emp("gone@kjsindia.com", "Staff", "Sales", ids["top"], status="disabled")
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['divya']}", headers=HDR, json={"manager_id": gone})
    assert r.status_code == 422, r.text
    r = await client.patch(
        f"{URL}/{ids['divya']}", headers=HDR, json={"manager_id": ids["ravi"]}
    )  # Ravi waits
    assert r.status_code == 422 and r.json()["code"] == "manager_not_placed", r.text
    assert (await get(ids["divya"])).reporting_to == ids["sales"]


async def test_an_unapproved_sign_up_is_never_touched(client):
    ids = await team()
    new = await emp("signup@kjsindia.com", status="pending")
    await login(client, ADMIN)
    for method, path, body in [
        ("PATCH", "", {"department": "HR", "manager_id": ids["hr"]}),
        ("PUT", "/access", {"allowed": True}),
        ("POST", "/remove", None),
    ]:
        r = await client.request(method, f"{URL}/{new}{path}", headers=HDR, json=body)
        assert r.status_code in (404, 409), (path, r.text)
    a = await seen_by(ADMIN)
    assert new not in by_id(a) and new not in by_id(a, "waiting") and new not in by_id(a, "removed")


async def test_removing_twice_and_restoring_an_active_person_are_refused(client):
    ids = await team()
    await login(client, ADMIN)
    assert (await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)).status_code == 200
    r = await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)
    assert r.status_code in (404, 409), r.text
    r = await client.post(f"{URL}/{ids['hr']}/restore", headers=HDR)
    assert r.status_code in (404, 409), r.text


# ---------- Deep moves ----------


async def test_removing_a_middle_manager_moves_only_their_direct_people(client):
    ids = await team()
    low = await emp("low@kjsindia.com", "Staff", "Sales", ids["divya"])  # Arjun > Divya > Low
    await login(client, ADMIN)
    r = await client.post(f"{URL}/{ids['divya']}/remove", headers=HDR)
    assert r.status_code == 200 and r.json()["moved"] == [low], r.text
    assert (await get(low)).reporting_to == ids["sales"]
    assert low in by_id(await seen_by(ADMIN))  # still in the tree


async def test_moving_a_manager_takes_their_whole_team_along(client):
    ids = await team()
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['hr']}", headers=HDR, json={"manager_id": ids["sales"]})
    assert r.status_code == 200, r.text
    people = by_id(await seen_by(ADMIN))
    assert people[ids["hrx"]]["manager_id"] == ids["hr"]  # Pooja still under Sunita, and still placed


async def test_a_long_chain_is_placed_and_a_loop_at_the_end_is_refused(client):
    ids = await team()
    chain = [ids["divya"]]
    for n in range(30):
        chain.append(await emp(f"c{n}@kjsindia.com", "Staff", "Sales", chain[-1]))
    assert chain[-1] in by_id(await seen_by(ADMIN))  # 32 levels under the top: still placed
    await login(client, ADMIN)
    r = await client.patch(f"{URL}/{ids['divya']}", headers=HDR, json={"manager_id": chain[-1]})
    assert r.status_code == 422 and r.json()["code"] == "bad_manager", r.text


# ---------- Who can open the window ----------


async def test_people_manage_alone_can_open_the_window(client):
    ids = await team()
    only = await emp("only@kjsindia.com", "Staff", "HR", ids["hr"], extras=["people.manage"])
    await login(client, "only@kjsindia.com")
    r = await client.get(URL, headers=HDR)
    assert r.status_code == 200 and r.json()["can_manage"] is True, r.text
    assert only in by_id(r.json())


async def test_the_tick_on_a_waiting_person_is_kept_once_placed(client):
    ids = await team()
    await login(client, ADMIN)
    assert (
        await client.put(f"{URL}/{ids['ravi']}/access", headers=HDR, json={"allowed": True})
    ).status_code == 200
    await client.patch(
        f"{URL}/{ids['ravi']}", headers=HDR, json={"department": "Sales", "manager_id": ids["sales"]}
    )
    assert by_id(await seen_by(ADMIN))[ids["ravi"]]["can_open"] is True


# ---------- Names and dates ----------


async def test_odd_names_and_a_missing_job_title_do_not_break_the_answer(client):
    ids = await team()
    await edit(ids["divya"], name="  <b>Ď</b> 😀 ", job_title="")
    p = by_id(await seen_by(ADMIN))[ids["divya"]]
    assert p["name"] == "  <b>Ď</b> 😀 " and p["job_title"] == ""  # as stored; the screen shows it as text


async def test_the_day_turns_at_midnight_ist_not_utc(client):
    ids = await team()
    from datetime import date

    await edit(ids["divya"], date_of_birth=date(1995, 12, 8))
    late = datetime(2026, 12, 7, 18, 40, tzinfo=timezone.utc)  # 00:10 IST on 8 Dec
    a = await seen_by(ADMIN, late)
    assert a["today"] == "2026-12-08" and by_id(a)[ids["divya"]]["birthday_in_days"] == 0
    assert by_id(await seen_by(ADMIN, AFTER))[ids["divya"]]["birthday_in_days"] == 1


async def test_a_viewer_never_gets_another_persons_year_of_birth(client):
    ids = await team()
    from datetime import date

    await edit(ids["divya"], date_of_birth=date(1995, 12, 20))
    await login(client, POOJA)
    text = (await client.get(URL, headers=HDR)).text
    assert "1995" not in text


async def test_a_plain_employee_still_cannot_open_it(client):
    await team()
    await login(client, DIVYA)
    assert (await client.get(URL, headers=HDR)).status_code == 403


async def test_the_soon_highlight_follows_people_ini(client, monkeypatch):
    from app.core.config import ini

    await team()
    assert (await seen_by(ADMIN))["birthday_soon_days"] == 7
    monkeypatch.setenv("KJS__PEOPLE__BIRTHDAY_SOON_DAYS", "3")
    ini.reload_now()
    assert (await seen_by(ADMIN))["birthday_soon_days"] == 3  # (bounds: test_people_base)


async def test_someone_who_can_manage_shows_as_allowed_and_the_tick_cannot_untick_them(client):
    ids = await team()
    only = await emp("only@kjsindia.com", "Staff", "HR", ids["hr"], extras=["people.manage"])
    p = by_id(await seen_by(ADMIN))[only]
    assert p["can_open"] is True and p["access_locked"] == "manage"
    await login(client, ADMIN)
    r = await client.put(f"{URL}/{only}/access", headers=HDR, json={"allowed": False})
    assert r.status_code == 409 and r.json()["code"] == "has_manage", r.text
    await login(client, "only@kjsindia.com")
    assert (await client.get(URL, headers=HDR)).status_code == 200  # still opens it, as the tick says
