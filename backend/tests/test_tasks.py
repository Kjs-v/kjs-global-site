"""Tasks: own tasks, giving tasks needs tasks.assign, status/outcome, filters, privacy."""

from tests.conftest import HDR, login, make_user


async def _old_task(email: str, title: str, due: str | None = None, **kw) -> int:
    """A task made before tickets (new work raises tickets): the old list still shows and finishes it."""
    from datetime import datetime

    from app.core.database import AsyncSessionLocal
    from app.services import task_service
    from tests.test_tickets_list import uid

    async with AsyncSessionLocal() as db:
        t = task_service.add(
            db,
            assignee_id=await uid(email),
            title=title,
            source=kw.pop("source", "own"),
            due_at=datetime.fromisoformat(due) if due else None,
            **kw,
        )
        await db.commit()
        return t.id


async def test_a_new_task_is_a_ticket(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    r = await client.post(
        "/api/v1/tasks", json={"title": "Call Al Noor", "due_at": "2020-01-01T10:00:00Z"}, headers=HDR
    )
    assert r.status_code == 201 and r.json()["source"] == "task" and r.json()["number"]
    assert "Due 01 Jan 2020" in r.json()["description"]
    assert [t["title"] for t in (await client.get("/api/v1/tickets")).json()["items"]] == ["Call Al Noor"]
    assert (await client.get("/api/v1/tasks")).json() == []  # no old task made


async def test_own_task_lifecycle(client):
    await make_user("e@kjsindia.com")
    await login(client, "e@kjsindia.com")
    tid = await _old_task("e@kjsindia.com", "Call Al Noor", "2020-01-01T10:00:00+00:00")
    assert [t["id"] for t in (await client.get("/api/v1/tasks?due=overdue")).json()] == [tid]
    r = await client.patch(
        f"/api/v1/tasks/{tid}", json={"status": "done", "outcome": "Sent quote"}, headers=HDR
    )
    assert r.json()["status"] == "done" and r.json()["completed_at"] and not r.json()["overdue"]
    assert (await client.get("/api/v1/tasks/stats")).json() == {
        "total": 1,
        "done": 1,
        "pending": 0,
        "overdue": 0,
    }


async def test_giving_tasks_needs_permission(client):
    await make_user("a@kjsindia.com")
    await make_user("b@kjsindia.com")
    await login(client, "a@kjsindia.com")
    r = await client.post("/api/v1/tasks", json={"title": "Do my work", "assignee_id": 2}, headers=HDR)
    assert r.status_code == 403 and r.json()["details"]["needs"] == "tasks.assign"
    assert (await client.get("/api/v1/tasks?assignee_id=2")).status_code == 403


async def test_manager_gives_task_and_assignee_is_notified(client):
    await make_user("boss@kjsindia.com", permissions=["leads.view", "tasks.assign"])
    await make_user("b@kjsindia.com")
    await login(client, "boss@kjsindia.com")
    staff = {c["name"]: c["id"] for c in (await client.get("/api/v1/employee/colleagues")).json()}
    r = await client.post(
        "/api/v1/tasks", json={"title": "Prepare samples", "assignee_id": staff["b"]}, headers=HDR
    )
    assert r.status_code == 201 and r.json()["source"] == "task"
    assert [p["id"] for p in r.json()["assignees"]] == [staff["b"]]

    await login(client, "b@kjsindia.com")
    mine = (await client.get("/api/v1/tickets")).json()["items"]
    assert [t["title"] for t in mine] == ["Prepare samples"]
    assert (await client.get("/api/v1/employee/notifications")).json()["unread"] == 1


async def test_other_peoples_tasks_are_private(client):
    await make_user("a@kjsindia.com")
    await make_user("b@kjsindia.com")
    await login(client, "a@kjsindia.com")
    tid = (await client.post("/api/v1/tasks", json={"title": "Secret"}, headers=HDR)).json()["id"]
    await login(client, "b@kjsindia.com")
    assert (await client.get("/api/v1/tasks")).json() == []
    assert (
        await client.patch(f"/api/v1/tasks/{tid}", json={"status": "done"}, headers=HDR)
    ).status_code == 404


async def test_tasks_need_login(client):
    assert (await client.get("/api/v1/tasks")).status_code == 401
