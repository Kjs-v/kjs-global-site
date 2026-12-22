from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, Field

from app.core.config.ini import cfg
from app.schemas.common import Email, OneLine, RequiredPhone

# The browser signs in with Firebase first; it sends the ID token it got (a signed proof of who it is),
# never the password. The email comes from the token, not from the form.
IdToken = Annotated[str, Field(min_length=20, max_length=4096)]


def _real_birthday(d: date | None) -> date | None:
    today = datetime.now(ZoneInfo(cfg().app.timezone)).date()  # today in IST, as the screen shows it
    if d is not None and not (date(1900, 1, 1) <= d <= today):
        raise ValueError("a date of birth between 1900 and today")
    return d


# Date of birth (Employees window > birthdays: others only ever see the day and month). Empty = not given.
Birthday = Annotated[date | None, AfterValidator(_real_birthday)]


class SignupIn(BaseModel):
    id_token: IdToken
    name: OneLine = Field(min_length=2, max_length=100)
    phone: RequiredPhone = Field(max_length=20)


class LoginIn(BaseModel):
    id_token: IdToken


class PasswordChangedIn(BaseModel):
    """Sent right after the browser changed the password in Firebase (with a fresh sign-in)."""

    id_token: IdToken


class MeOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    role_name: str | None = None  # the person's role (roles table, Part 3); None: no role yet (the old rule)
    permissions: list[str]
    modules: dict[str, bool] = {}  # portal area -> can this person use it (config/modules.ini)
    limits: dict[
        str, int
    ] = {}  # limits the portal checks as you type, from config/*.ini (no copies in the frontend)
    new_look: bool = False  # the new portal look is on (config/portal.ini)
    theme: str = "light"  # this person's portal colours: light | dark (users.theme)
    theme_toggle: bool = False  # the light / dark switch is on (config/portal.ini); off = always light
    draft_hours: int = 8  # how long a half-filled form is kept in the browser (config/portal.ini)
    photo_file_id: int | None = None  # my profile photo (newest picture), shown in the top bar and sidebar


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str | None
    role: str
    role_id: int | None = None  # their role (roles table, Part 3); `permissions` are their own extra ticks
    status: str
    permissions: list[str]
    # What their role gives (copied onto them, users.role_permissions): shown ticked and greyed on the Permissions
    # box. Read-only here: saving permissions only ever saves `permissions` (the extras)
    role_permissions: list[str] = []
    created_at: datetime
    employee_code: str = ""
    branch: str = ""  # shown as "Department"
    job_title: str = ""
    reporting_to: int | None = None
    date_of_birth: date | None = None
    # Sign-up decision: who approved or rejected it, when, and why it was rejected
    approved_by: int | None = None
    approved_at: datetime | None = None
    rejection_reason: str | None = None

    model_config = {"from_attributes": True}


class ApproveIn(BaseModel):
    permissions: list[str] = Field(default_factory=list)


class RejectIn(BaseModel):
    reason: OneLine = Field(min_length=3, max_length=500)  # required: the person may ask why


class PermissionsIn(BaseModel):
    permissions: list[str] = Field(default_factory=list, max_length=50)


class JobTitleIn(BaseModel):
    name: OneLine = Field(min_length=2, max_length=60)


class StaffDetailsIn(BaseModel):
    """What the admin sets on the User Creation Form (and can change later)."""

    employee_code: OneLine = Field(min_length=1, max_length=40)
    branch: OneLine = Field(min_length=1, max_length=80)  # "Department" on screen
    role: Literal["admin", "employee"]  # "Admin access" on screen
    job_title: OneLine = Field(default="", max_length=60)  # empty or a name from job_titles
    reporting_to: int | None = None  # empty = top of the chain (the top admin reports to no one)
    date_of_birth: Birthday = None


class UserCreateIn(StaffDetailsIn):
    name: OneLine = Field(min_length=2, max_length=100)
    email: Email
    phone: RequiredPhone = Field(max_length=20)


class UserPatchIn(BaseModel):
    """Edit an account: only the fields sent change (two admins editing different fields don't undo
    each other). The result is checked as a whole (UserUpdateIn)."""

    name: OneLine | None = Field(default=None, min_length=2, max_length=100)
    phone: RequiredPhone | None = Field(default=None, max_length=20)
    employee_code: OneLine | None = Field(default=None, min_length=1, max_length=40)
    branch: OneLine | None = Field(default=None, min_length=1, max_length=80)
    role: Literal["admin", "employee"] | None = None
    job_title: OneLine | None = Field(default=None, max_length=60)
    reporting_to: int | None = None
    date_of_birth: Birthday = None


class UserUpdateIn(StaffDetailsIn):
    name: OneLine = Field(min_length=2, max_length=100)
    phone: RequiredPhone = Field(max_length=20)
