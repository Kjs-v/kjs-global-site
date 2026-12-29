"""Test setup: a throwaway Postgres (docker compose --profile test up -d test-db),
migrated once, emptied before every test. Tests never touch Neon."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://kjs_test:kjs_test@127.0.0.1:5433/kjs_test"
)
os.environ.update(
    {
        "APP_ENV": "test",
        "DATABASE_URL": TEST_DB,
        "MIGRATION_DATABASE_URL": TEST_DB,
        # Migration 0044 stops when staff exist but tech@kjsindia.com doesn't (a real database must not get roles without
        # a super admin). The test database still has the last run's rows when it migrates: allowed here only.
        "KJS_ROLES_ALLOW_NO_SUPER_ADMIN": "1",
        "LLM_PROVIDER": "none",  # no real AI calls in tests
        "STAFF_BOT_KEY": "",  # nor from KJS Bot
        "FIREBASE_SERVICE_ACCOUNT": "",  # never the real Firebase from tests (conftest fakes it)
        # never the real monitoring server from tests (a push cut off when its test ends can leave a lock behind)
        "MONITORING_BASE_URL": "",
        "MONITORING_API_KEY": "",
        "MONITORING_FEED_KEY": "",
        "SECRET_KEY": "test-secret",
        "STORAGE_DRIVER": "local",
        "FILE_STORAGE_PATH": tempfile.mkdtemp(prefix="kjs-test-files-"),
    }
)

import pytest  # noqa: E402

# helpers moved out of test files keep pytest's detailed assert messages
pytest.register_assert_rewrite("tests.helpers")
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.database import AsyncSessionLocal, engine  # noqa: E402
from app.core.rate_limit import reset_all as reset_rate_limits  # noqa: E402
from app.main import app  # noqa: E402
from app.services import auth_service  # noqa: E402

BACKEND = Path(__file__).parent.parent
HDR = {"x-requested-with": "kjs"}


def real_png(size: tuple[int, int] = (4, 4)) -> bytes:
    """A real PNG (Pillow): website and profile pictures are opened and shrunk on upload (R43)."""
    import io

    from PIL import Image

    b = io.BytesIO()
    Image.new("RGB", size, (200, 150, 60)).save(b, "PNG")
    return b.getvalue()


def pytest_sessionstart(session):
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True, env=os.environ.copy()
    )


@pytest.fixture(autouse=True)
async def clean_db():
    # TRUNCATE is allowed on audit_log (the trigger blocks row UPDATE/DELETE only).
    async with engine.begin() as conn:
        tables = (
            (
                await conn.execute(
                    text(
                        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                    )
                )
            )
            .scalars()
            .all()
        )
        await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        await conn.execute(
            text(
                "INSERT INTO categories (slug, name, description, sort_order, is_active) "
                "VALUES ('coffee', 'Coffee', 'Coffee things', 1, true)"
            )
        )
        await conn.execute(
            text(  # the leave types as migration 0074 starts them
                "INSERT INTO leave_types (code, name, paid, half_day, needs_document, archived, departments, "
                "min_service_months, sort_order) SELECT code, initcap(code) || ' leave', code <> 'unpaid', true, "
                "false, false, CAST('[]' AS jsonb), 0, n FROM unnest(ARRAY['casual','sick','earned','unpaid']) "
                "WITH ORDINALITY AS t(code, n)"
            )
        )
        await conn.execute(
            text(  # the protected list as migrations 0052 and 0084 start it (the TRUNCATE above emptied it)
                "INSERT INTO protected_permissions (key) VALUES ('jobs.manage'), ('leads.assign'), ('leads.download'), "
                "('announcements.send')"
            )
        )
    reset_rate_limits()
    from app.core.config import ini as _ini

    _ini.set_portal_values({})  # portal-set job settings (plan B2) never leak from one test to the next
    from app.core import permissions as _perms
    from app.services import bot_settings_service as _bot_settings

    _bot_settings.use(None)  # what the super admin set for KJS Bot
    _perms.set_protected(_perms.DEFAULT_PROTECTED)  # the protected list as migration 0052 starts it (plan F)
    yield


@pytest.fixture(autouse=True)
def verified_emails_required(monkeypatch):
    """config/app.ini may have require_verified_email = false for a while (Firebase emails failing): tests
    run with the safe value unless one says otherwise (test_firebase_login.verified_rule).
    Same for config/modules.ini: a release may switch areas off, but every area is tested, so all start "on"
    (a test switches one off with the `modules` fixture in test_modules.py)."""
    from app.core.config import ini
    from app.core.modules import AREAS

    monkeypatch.setenv("KJS__APP__REQUIRE_VERIFIED_EMAIL", "true")
    for a in AREAS:
        monkeypatch.setenv(f"KJS__MODULES__{a.upper()}", "on")
    ini.reload_now()
    yield
    monkeypatch.undo()
    ini.reload_now()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# ---------- A fake Firebase (tests never call the real one) ----------
# A fake ID token names its account: id_token("e@kjsindia.com") signs in as e@kjsindia.com, whose Firebase uid
# is uid_of("e@kjsindia.com"). Anything else is refused like a fake or expired token.
FAKE_TOKEN = "fake-firebase-token:"
FAKE_UNVERIFIED = "fake-firebase-unverified:"


def uid_of(email: str) -> str:
    # Cut to 128 like a real Firebase uid (users.firebase_uid is 128): a very long test email still fits
    return f"uid-{email.lower()}"[:128]


def id_token(email: str, verified: bool = True, signed_in_seconds_ago: int = 0) -> str:
    return f"{FAKE_TOKEN if verified else FAKE_UNVERIFIED}{email}|{int(time.time()) - signed_in_seconds_ago}"


class FakeFirebase:
    def __init__(self):
        self.created: dict[str, str] = {}  # uid -> email (Firebase accounts that exist)
        self.deleted: list[str] = []
        self.disabled: dict[str, bool] = {}
        self.reset: dict[str, str] = {}  # uid -> one-time password set on a reused account
        self.valid_after_ms: dict[str, int] = {}  # uid -> when the password last changed (ms)

    async def verify_token(self, token: str) -> dict:
        for prefix, verified in ((FAKE_TOKEN, True), (FAKE_UNVERIFIED, False)):
            if token.startswith(prefix):
                email, signed_in_at = token[len(prefix) :].rsplit("|", 1)
                return {
                    "uid": uid_of(email),
                    "email": email.lower(),
                    "email_verified": verified,
                    "auth_time": int(signed_in_at),
                    "valid_after_ms": self.valid_after_ms.get(uid_of(email), 0),
                }
        from app.core.firebase import BadToken

        raise BadToken("InvalidIdTokenError")

    async def create_user(self, email: str, password: str, name: str) -> str:
        self.created[uid_of(email)] = email
        return uid_of(email)

    async def ensure_user(self, email: str, password: str, name: str) -> str:
        return await self.create_user(email, password, name)

    async def uid_by_email(self, email: str) -> str | None:
        return next((uid for uid, e in self.created.items() if e == email), None)

    async def reset_account(self, uid: str, password: str, name: str) -> None:
        self.reset[uid] = password

    async def tokens_valid_after_ms(self, uid: str) -> int | None:
        return None if uid in self.deleted else self.valid_after_ms.get(uid, 0)

    async def delete_user(self, uid: str) -> None:
        self.deleted.append(uid)

    async def set_disabled(self, uid: str, disabled: bool) -> None:
        self.disabled[uid] = disabled


@pytest.fixture(autouse=True)
def fake_firebase(monkeypatch):
    from app.core import firebase

    fake = FakeFirebase()
    for name in (
        "verify_token",
        "create_user",
        "ensure_user",
        "uid_by_email",
        "reset_account",
        "delete_user",
        "set_disabled",
        "tokens_valid_after_ms",
    ):
        monkeypatch.setattr(firebase, name, getattr(fake, name))
    monkeypatch.setattr(firebase, "enabled", lambda: True)
    return fake


async def make_user(
    email: str,
    password: str = "password1234",
    role: str = "employee",
    status: str = "active",
    permissions: list[str] | None = None,
    linked: bool = True,
):
    """A staff account. linked=False: an account from before Firebase (no firebase_uid yet).
    `password` is only for the old password hash of such accounts; Firebase keeps real passwords.
    Returns the User, read back in a fresh session that is then closed (detached: `.id`, `.email` etc. are loaded)."""
    from sqlalchemy import select

    from app.core.security import hash_password
    from app.models.user import User

    async with AsyncSessionLocal() as db:
        if role == "admin":
            await auth_service.ensure_admin(db, email, password)
            email = email.lower()  # ensure_admin stores it lower-cased
        else:
            db.add(
                User(
                    name=email.split("@")[0],
                    email=email,
                    password_hash=None if linked else hash_password(password),
                    firebase_uid=uid_of(email) if linked else None,
                    role=role,
                    status=status,
                    permissions=permissions or ["leads.view"],
                )
            )
            await db.commit()
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User).where(User.email == email))


async def login(client: AsyncClient, email: str, password: str = "password1234"):
    """Logs in as this person (with a fake Firebase ID token; `password` is kept so old calls still read well)."""
    r = await client.post("/api/v1/auth/login", json={"id_token": id_token(email)}, headers=HDR)
    assert r.status_code == 200, r.text
    return r


async def signed_in(client: AsyncClient, email: str, **kw):
    """make_user(email, **kw) then login(client, email). Returns the User."""
    user = await make_user(email, **kw)
    await login(client, email)
    return user
