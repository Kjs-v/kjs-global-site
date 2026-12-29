"""Permission keys (backlog D5).

Routes check a *permission*, never a role name. A role (the roles table, Part 3) is a named bundle of
permissions; a person gets one role plus any extras ticked for them. Before roles (and for an account with no role):
- admin    -> every permission except the super admin's own keys and the protected ones (ADMIN_BASE)
- employee -> EMPLOYEE_DEFAULTS, plus any extras the admin ticks for that person
Adding a new permission = add a line here + use require_permission("...") on the route (and tick it in the roles
that should have it: Settings > Roles).
"""

PERMISSIONS: dict[str, str] = {
    "leads.view": "See and work on website / Koko leads",
    "leads.view_all": "See leads assigned to anyone (not only own)",
    "catalog.edit": "Add and edit products",
    "staff.approve": "Approve new staff and set their permissions",
    "audit.view": "See the audit log",
    "calendar.edit": "Manage the holiday calendar",
    "attendance.manage": "See team attendance and approve regularizations",
    "attendance.download": "Download team attendance and leave as Excel (only what they may see on screen)",
    "leave.approve_hr": "Leave: the HR step (the second approval, after the manager)",
    "leave.manage": "Leave: types, policies and the go-live date",
    "leave.adjust": "Leave: add or take days by hand on someone's balance",
    "boards.manage": "Create and run order boards",
    "assign.manage": "Set up and run auto-assign",
    "content.edit": "Edit website text, offers and Koko knowledge",
    "website.layout": "Website builder: the sections of each website page and the client packs shown",
    "tasks.assign": "Give tasks to other staff and see everyone's tasks",
    "files.approve": "Approve requests to delete files",
    "insights.view": "See Website insights (what visitors view, search and click)",
    "monitoring.view": "See Employee Monitoring (live status, alerts, reports) of the people who report to them",
    "monitoring.approve": "Approve or reject laptop unlock requests of the people who report to them",
    "people.view": "See the Employees window on the attendance page (lists, trees, absent today, birthdays)",
    "people.manage": "Build the hierarchy in the Employees window: place people, set department and manager, remove",
    "roles.manage": "Add, edit and delete roles (the super admin)",
    # Everyone logged in sees and works on tickets; only this key changes the ticket settings and deletes tickets
    "tickets.manage": "Ticket settings (words, lists, SLA, auto-assign, P1) and deleting tickets (the super admin)",
    # The office TV (/screen) and Super admin > Manage dashboard: like tickets.manage, the super admin only
    "screen.manage": "Office TV screen: its pages, pop-ups, sales targets, people shown and connected TVs (the super admin)",
    # KJS Bot's AI (Super admin > Manage KJS Bot): like screen.manage, the super admin only
    "bot.manage": "KJS Bot: its instructions, limits, pausing its AI, and its usage (the super admin)",
    # Decision 18: without it you give only roles below your own; the Admin role has it (admins still make admins)
    "roles.give_equal": "May give a role equal to their own (not only roles below theirs)",
    # Plan B: Settings > Background jobs. NOT in ADMIN_BASE: nobody has it until it is given (protected, plan F)
    "jobs.manage": "Background jobs: switch each one on or off, run it now, see how it last ran",
    # Plan E / F (11 Dec): given person by person (protected); nobody has them until they are given
    "leads.assign": "Assign leads and records to people from the leads page (raises a ticket for each)",
    "leads.download": "Download lead data as Excel (a PIN is coming later)",
    "permissions.give_protected": "Give and remove protected permissions (a trusted admin; the super admin gives it)",
    # Backlog R146: records sent by the KJS lead platform (the sending itself is a machine call with its own secret)
    # Lead harvesting (the lead platform inside the portal). view: read everything; work: notes, status, follow-ups,
    # sending to the portal; manage: search tasks, block list, review queue, fair contacts, giving leads to anyone.
    # Without manage, a person sees the leads given to them and the ones not given to anyone.
    "harvest.view": "Lead harvesting: see the leads, search tasks, block list, reports and the agent's status",
    "harvest.work": "Lead harvesting: work leads (notes, calls, status, follow-ups, send to the portal)",
    "harvest.manage": "Lead harvesting: manage the agent (search tasks, block list, review queue, fair contacts, all leads)",
    # Protected, given person by person: one message reaches every member of staff
    "announcements.send": "Send an announcement to all staff and see who has read it",
    "records.lead_agent": "See which buyer records came from the lead agent, and the lead agent's status",
}

EMPLOYEE_DEFAULTS: list[str] = ["leads.view"]
# What the HR role starts with (a new install and the tests; on a live server the role is edited in Settings > Roles)
HR_DEFAULTS: list[str] = [
    "attendance.download",
    "attendance.manage",
    "audit.view",
    "calendar.edit",
    "leave.adjust",
    "leave.approve_hr",
    "leave.manage",
    "staff.approve",
    "tasks.assign",
]

# What an admin had before roles (and what the Admin role starts with): everything except the super admin's own
# keys (managing roles, the ticket settings). jobs.manage is left out on purpose too: it is given person by person
# (plan B / F)
ADMIN_BASE: frozenset[str] = frozenset(PERMISSIONS) - {
    "roles.manage",
    "tickets.manage",
    "screen.manage",
    "bot.manage",
    "jobs.manage",
    "leads.assign",
    "leads.download",
    "announcements.send",
    "permissions.give_protected",
}

# ---------- Protected permissions (plan F) ----------
# Only the super admin, or a trusted admin (permissions.give_protected) who has that permission too, gives or removes
# a protected one. Having one never makes you "above" someone else (role_service.check_can_change). The super admin
# edits the list (protected_permissions table, Settings > Protected permissions); these two are always on it.
GIVE_PROTECTED = "permissions.give_protected"
ALWAYS_PROTECTED: frozenset[str] = frozenset({GIVE_PROTECTED, "roles.manage"})
DEFAULT_PROTECTED: frozenset[str] = frozenset(
    {"jobs.manage", "leads.assign", "leads.download", "announcements.send"}
)  # migrations 0052, 0084
_protected: frozenset[str] = (
    DEFAULT_PROTECTED  # the list as last read from the database (until then: defaults)
)


def set_protected(keys) -> None:
    """The list as saved (services/protected_service.py loads it). Unknown keys are dropped."""
    global _protected
    _protected = frozenset(k for k in keys if k in PERMISSIONS)


def protected() -> frozenset[str]:
    return _protected | ALWAYS_PROTECTED


# Given person by person: never count towards who is "above" whom, even if taken off the protected list (else one
# admin holding jobs.manage could change or disable every other admin again)
PERSON_BY_PERSON: frozenset[str] = frozenset(
    {"jobs.manage", "leads.assign", "leads.download", "announcements.send", GIVE_PROTECTED}
)


def unranked() -> frozenset[str]:
    """Keys left out when comparing two people's access: the protected list, plus the person-by-person keys."""
    return protected() | PERSON_BY_PERSON


def effective_permissions(user_or_role, extra: list[str] | None = None) -> set[str]:
    """What a person may do (Part 3, real roles): their role's permissions plus their own extra ticks.

    Pass the user. Their role's permissions are copied onto them (users.role_permissions) whenever the role or its
    permissions change (services/role_service.py, same transaction), so this needs no database read.
    A person with no role yet (before migration 0044, or an account made the old way) keeps the old rule from
    users.role: admin = everything but roles.manage, employee = leads.view + the extras.
    The old call effective_permissions(role, extra) still works and gives the old rule."""
    if isinstance(user_or_role, str):
        role, role_id, from_role = user_or_role, None, None
    else:
        u = user_or_role
        role, role_id, from_role, extra = (
            u.role,
            getattr(u, "role_id", None),
            getattr(u, "role_permissions", None),
            u.permissions,
        )
    if role_id is not None:
        base = set(from_role or [])
    elif role == "admin":
        base = set(ADMIN_BASE)
    else:
        base = set(EMPLOYEE_DEFAULTS)
    return {p for p in base | set(extra or []) if p in PERMISSIONS}
