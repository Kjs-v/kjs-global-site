"""get_or_404 (app/core/lookup.py): the row, or the same 404 the services raised by hand."""

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.core.lookup import get_or_404
from app.models.user import User
from tests.conftest import HDR, login, make_user


async def test_found_row_comes_back():
    await make_user("lookup-found@kjsindia.com")
    async with AsyncSessionLocal() as db:
        uid = (
            await db.execute(select(User.id).where(User.email == "lookup-found@kjsindia.com"))
        ).scalar_one()
        row = await get_or_404(db, User, uid, "User not found.")
        assert row.id == uid and row.email == "lookup-found@kjsindia.com"
        # options go to db.get unchanged (row lock + fresh read)
        locked = await get_or_404(
            db, User, uid, "User not found.", with_for_update=True, populate_existing=True
        )
        assert locked is row


@pytest.mark.parametrize("ident", [0, -1, 2**31 - 1])
async def test_missing_row_is_404_not_found_with_the_message(ident):
    async with AsyncSessionLocal() as db:
        with pytest.raises(AppError) as e:
            await get_or_404(db, User, ident, "User not found.")
    assert (e.value.status_code, e.value.code, e.value.message) == (404, "not_found", "User not found.")


async def test_api_still_answers_404_with_the_same_body(client):
    # One converted path end to end: a holiday that doesn't exist (calendar_service.delete)
    await make_user("root@kjsindia.com", role="admin")
    await login(client, "root@kjsindia.com")
    r = await client.delete("/api/v1/admin/holidays/999999", headers=HDR)
    assert r.status_code == 404
    assert (r.json()["code"], r.json()["message"]) == ("not_found", "Holiday not found.")
