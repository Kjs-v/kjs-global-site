"""The shared test helpers in conftest do what the other tests rely on."""

from tests.conftest import make_user


async def test_make_user_returns_the_new_person():
    u = await make_user("helper@kjsindia.com", status="pending", permissions=["files.approve"])
    assert u.id and u.email == "helper@kjsindia.com"
    assert (u.role, u.status, u.permissions) == ("employee", "pending", ["files.approve"])


async def test_make_user_returns_an_admin():
    u = await make_user("Boss@KJSindia.com", role="admin")
    assert u.id and u.email == "boss@kjsindia.com" and u.role == "admin" and u.status == "active"
