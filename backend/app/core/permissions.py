"""Permission keys (backlog D5).

Routes check a *permission*, never a role name. A role (the roles table, Part 3) is a named bundle of
permissions; a person gets one role plus any extras ticked for them. Before roles (and for an account with no role):
- admin    -> every permission except roles.manage, tickets.manage and jobs.manage (ADMIN_BASE)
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
    # Decision 18: without it you give only roles below your own; the Admin role has it (admins still make admins)
    "roles.give_equal": "May give a role equal to their own (not only roles below theirs)",
    # Plan B: Settings > Background jobs. NOT in ADMIN_BASE: nobody has it until it is given (protected, plan F)
    "jobs.manage": "Background jobs: switch each one on or off, run it now, see how it last ran",
}

EMPLOYEE_DEFAULTS: list[str] = ["leads.view"]

# What an admin had before roles (and what the Admin role starts with): everything except the super admin's own
# keys (managing roles, the ticket settings). jobs.manage is left out on purpose too: it is given person by person
# (plan B / F)
ADMIN_BASE: frozenset[str] = frozenset(PERMISSIONS) - {"roles.manage", "tickets.manage", "jobs.manage"}
# Given person by person: having one never makes you "above" someone else (role_service.check_can_change), else one
# admin given jobs.manage could change or disable every other admin (plan F)
UNRANKED: frozenset[str] = frozenset({"jobs.manage"})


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
