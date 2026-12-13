"""The shared test helpers in conftest do what the other tests rely on."""

from tests.conftest import make_user, signed_in


async def test_make_user_returns_the_new_person():
    u = await make_user("helper@kjsindia.com", status="pending", permissions=["files.approve"])
    assert u.id and u.email == "helper@kjsindia.com"
    assert (u.role, u.status, u.permissions) == ("employee", "pending", ["files.approve"])


async def test_make_user_returns_an_admin():
    u = await make_user("Boss@KJSindia.com", role="admin")
    assert u.id and u.email == "boss@kjsindia.com" and u.role == "admin" and u.status == "active"


async def test_signed_in_makes_the_person_and_logs_in(client):
    u = await signed_in(client, "in@kjsindia.com", permissions=["leads.view", "tasks.assign"])
    assert u.email == "in@kjsindia.com" and u.permissions == ["leads.view", "tasks.assign"]
    me = (await client.get("/api/v1/auth/me")).json()
    assert me["email"] == "in@kjsindia.com"
