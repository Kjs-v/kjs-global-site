"""Super admin > Manage KJS Bot: who may, what is refused, and that the bot obeys it. The AI is faked."""

import pytest
from sqlalchemy import func, select

from app.core.config import ini, settings
from app.core.database import AsyncSessionLocal
from app.core.errors import AppError
from app.core.permissions import ADMIN_BASE, PERMISSIONS
from app.models.audit import AuditLog
from app.models.bot_settings import BotSettings
from app.models.user import User
from app.services import bot_ai, bot_settings_service, role_service
from tests.conftest import HDR, login, make_user
from tests.helpers.chat import _team
from tests.helpers.tickets_foundation import person
from tests.test_bot_ai import _open, _say, ai  # noqa: F401

S = "/api/v1/bot/settings"
BODY = {"version": 0, "ai_on": True, "instructions": "", "per_person": None, "total": None}


async def _super(client):
    await person("tech@kjsindia.com", "Super admin")
    await login(client, "tech@kjsindia.com")


async def _put(client, **change):
    return await client.put(S, json=BODY | change, headers=HDR)


async def test_only_the_super_admin(client):
    assert (await client.get(S)).status_code == 401
    await make_user("e@kjsindia.com")
    await person("admin@kjsindia.com", "Admin")
    for who in ("e@kjsindia.com", "admin@kjsindia.com"):
        await login(client, who)
        assert (await client.get(S)).status_code == 403, who
        assert (await _put(client, ai_on=False)).status_code == 403, who
    assert "bot.manage" in PERMISSIONS and "bot.manage" not in ADMIN_BASE
    assert bot_settings_service.current()["ai_on"] is True


async def test_never_given_as_a_personal_extra():
    await person("tech@kjsindia.com", "Super admin")
    async with AsyncSessionLocal() as db:
        sup = await db.scalar(select(User).where(User.email == "tech@kjsindia.com"))
        with pytest.raises(AppError) as e:
            role_service.check_can_give(sup, ["bot.manage"], extras=True)
    assert e.value.status_code == 403


async def test_the_page_before_any_save_and_never_the_key(client, monkeypatch):
    monkeypatch.setattr(settings, "STAFF_BOT_KEY", "very-secret-key")
    await _super(client)
    r = await client.get(S)
    out = r.json()
    assert {k: out[k] for k in BODY} == BODY and out["key_set"] is True and "very-secret" not in r.text
    assert out["defaults"] == {"per_person": 50, "total": 2000}
    assert len(out["usage"]) == 7 and out["usage"][0]["questions"] == 0


async def test_a_save_reaches_the_bot_and_the_log(client, ai, monkeypatch):  # noqa: F811
    await _team("ravi")
    await _super(client)
    r = await _put(client, instructions="  Say Namaste first.  ", per_person=1)
    assert r.status_code == 200, r.text
    assert (r.json()["version"], r.json()["instructions"], r.json()["per_person"]) == (
        1,
        "Say Namaste first.",
        1,
    )
    async with AsyncSessionLocal() as db:
        q = select(func.count()).where(AuditLog.action == "bot_settings.update")
        assert await db.scalar(q) == 1
    cid = await _open(client)
    assert (await _say(client, cid, "hi"))["body"] == "Hello!"
    sent = ai.sent[0]["system"]
    assert sent.index("COMPANY NOTES") < sent.index("Say Namaste first.") < sent.index("RULES (they win")
    assert "daily limit" in (await _say(client, cid, "hi again"))["body"]
    await login(client, "tech@kjsindia.com")
    today = (await client.get(S)).json()["usage"][0]
    assert (today["people"], today["questions"], today["tokens"]) == (1, 1, 10)


async def test_paused_is_at_once_and_commands_still_work(client, ai):  # noqa: F811
    await _team("ravi")
    cid = await _open(client)
    await _super(client)
    assert (await _put(client, ai_on=False)).status_code == 200
    await login(client, "ravi@kjsindia.com")
    assert (await client.get("/api/v1/auth/me")).json()["modules"]["bot_ai"] is False
    assert (await _say(client, cid, "my tickets?"))["body"] == "I only know a few commands. Try /help"
    assert (await _say(client, cid, "/tickets"))["body"] == "No open tickets on you." and ai.sent == []


async def test_another_process_reads_the_save_from_the_database(client):
    await _super(client)
    await _put(client, ai_on=False)
    bot_settings_service.use(None)  # as a process that has not read it yet
    assert bot_settings_service.current()["ai_on"] is True
    await bot_settings_service.load()
    assert bot_settings_service.current()["ai_on"] is False


async def test_a_stale_save_changes_nothing(client):
    await _super(client)
    assert (await _put(client, instructions="first")).status_code == 200
    r = await _put(client, instructions="second")  # still version 0
    assert r.status_code == 409 and r.json()["code"] == "settings_changed"
    assert (await client.get(S)).json()["instructions"] == "first"
    assert bot_settings_service.current()["instructions"] == "first"


@pytest.mark.parametrize(
    "bad",
    [
        {"per_person": 0}, {"per_person": 1001}, {"per_person": "5"}, {"per_person": True}, {"per_person": 1.5},
        {"total": 0}, {"total": 100_001}, {"ai_on": 1}, {"ai_on": None}, {"instructions": None},
        {"instructions": "x" * 2001}, {"instructions": "x" * 20_001}, {"version": -1}, {"rules": "none"},
    ],
)  # fmt: skip
async def test_odd_values_are_refused(client, bad):
    await _super(client)
    assert (await _put(client, **bad)).status_code == 422, bad
    assert (await client.get(S)).json()["version"] == 0


async def test_the_longest_instructions_are_accepted(client):
    await _super(client)
    assert (await _put(client, instructions="x" * 2000)).status_code == 200


async def test_a_hand_edited_row_never_breaks_the_bot(client):
    async with AsyncSessionLocal() as db:
        db.add(
            BotSettings(
                id=1, data={"ai_on": "yes", "instructions": 7, "per_person": -4, "total": True}, version=3
            )
        )
        await db.commit()
    await bot_settings_service.load()
    now = bot_settings_service.current()
    assert now == {"ai_on": True, "instructions": "", "per_person": 50, "total": 2000}


async def test_text_saved_before_the_limit_was_lowered_never_blocks_a_pause(client, monkeypatch):
    await _super(client)
    await _put(client, instructions="x" * 200)
    monkeypatch.setenv("KJS__BOT__AI_INSTRUCTIONS_MAX", "100")
    ini.reload_now()
    r = await _put(client, version=1, instructions="x" * 200, ai_on=False)
    assert r.status_code == 200 and r.json()["ai_on"] is False
    assert (await _put(client, version=2, instructions="y" * 200)).status_code == 422


async def test_a_nul_character_is_dropped(client):
    await _super(client)
    assert (await _put(client, instructions="Hello\x00 team")).json()["instructions"] == "Hello team"


async def test_until_the_settings_are_read_the_ai_waits(monkeypatch):
    monkeypatch.setattr(settings, "STAFF_BOT_KEY", "k")
    monkeypatch.setattr(bot_settings_service, "_read", False)
    u = User(role="employee")
    assert bot_ai.ready(u) is False
    await bot_settings_service.load()
    assert bot_ai.ready(u) is True


async def test_a_read_that_began_before_a_save_does_not_undo_it(client, monkeypatch):
    await _super(client)
    real = bot_settings_service.AsyncSessionLocal

    class SaveMeanwhile:
        """The read's session: the pause is saved after its query, before the result is used."""

        async def __aenter__(self):
            self.db = real()
            await self.db.__aenter__()
            return self

        async def scalar(self, q):
            return await self.db.scalar(q)

        async def __aexit__(self, *a):
            await self.db.__aexit__(*a)
            assert (await _put(client, ai_on=False)).status_code == 200

    monkeypatch.setattr(bot_settings_service, "AsyncSessionLocal", SaveMeanwhile)
    await bot_settings_service.load()
    assert bot_settings_service.ai_on() is False


async def test_the_page_follows_the_bot_switch(client, monkeypatch):
    await _super(client)
    monkeypatch.setenv("KJS__MODULES__BOT", "off")
    ini.reload_now()
    assert (await client.get(S)).status_code == 404
