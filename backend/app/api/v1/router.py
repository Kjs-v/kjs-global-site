from fastapi import APIRouter

from app.api.v1.endpoints import (
    admin,
    announcements,
    assign,
    attendance,
    attendance_report,
    auth,
    boards,
    bot,
    chat,
    complaints,
    content,
    employee,
    files,
    hero,
    holiday_import,
    jobs,
    koko,
    lead_agent,
    lead_harvest,
    leads_hub,
    leave,
    leave_overview,
    leave_requests,
    leave_runs,
    monitoring,
    monitoring_link,
    people,
    public,
    roles,
    screen,
    showcase,
    site_builder,
    site_insights,
    tasks,
    ticket_comments,
    ticket_links,
    tickets,
)
from app.core.modules import area

api_router = APIRouter()
# `dependencies=area(...)`: every route of that router belongs to one portal area (config/modules.ini)

api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(public.router, prefix="/public", tags=["Public"])
api_router.include_router(site_insights.public_router, prefix="/public/insights", tags=["Public"])  # no login
api_router.include_router(
    site_insights.router,
    prefix="/admin/site-insights",
    tags=["Website insights"],
    dependencies=area("site_insights"),
)
api_router.include_router(koko.router, prefix="/koko", tags=["Koko AI"])
api_router.include_router(employee.router, prefix="/employee", tags=["Employee"])
api_router.include_router(
    leads_hub.router, prefix="/admin/leads-hub", tags=["Leads page"]
)  # always on (leads)
api_router.include_router(admin.router, prefix="/admin", tags=["Admin"])  # areas set per route
api_router.include_router(holiday_import.router, prefix="/admin", tags=["Admin"])
api_router.include_router(
    attendance.router, prefix="/attendance", tags=["Attendance"], dependencies=area("attendance")
)
api_router.include_router(
    attendance_report.router, prefix="/attendance", tags=["Attendance"], dependencies=area("attendance")
)
api_router.include_router(
    leave_requests.router, prefix="/attendance", tags=["Attendance"], dependencies=area("attendance")
)
api_router.include_router(leave.router, prefix="/leave", tags=["Leave"])  # area set per route
api_router.include_router(leave_runs.router, prefix="/leave", tags=["Leave"])
api_router.include_router(leave_overview.router, prefix="/leave", tags=["Leave"])
api_router.include_router(tasks.router, prefix="/tasks", tags=["Tasks"])
api_router.include_router(tickets.router, prefix="/tickets", tags=["Tickets"], dependencies=area("tickets"))
api_router.include_router(
    ticket_comments.router, prefix="/tickets", tags=["Tickets"], dependencies=area("tickets")
)
api_router.include_router(
    ticket_links.router, prefix="/tickets", tags=["Tickets"], dependencies=area("tickets")
)
api_router.include_router(complaints.router, prefix="/complaints", tags=["Complaints"])  # always on, no area
api_router.include_router(
    files.router, prefix="/files", tags=["Files"]
)  # area of each file's owner: file_service
api_router.include_router(
    boards.router, prefix="/boards", tags=["Order boards"], dependencies=area("order_boards")
)
api_router.include_router(assign.router, prefix="/assign", tags=["Auto-assign"], dependencies=area("batches"))
api_router.include_router(
    content.router, prefix="/content", tags=["Website content"], dependencies=area("website_admin")
)
api_router.include_router(hero.public_router, prefix="/public/hero", tags=["Public"])  # no login
api_router.include_router(
    hero.router, prefix="/content/hero", tags=["Website content"], dependencies=area("website_admin")
)
api_router.include_router(
    showcase.public_router, prefix="/public", tags=["Public"]
)  # /brand-partners, /activity: no login
api_router.include_router(
    showcase.router, prefix="/content/showcase", tags=["Website content"], dependencies=area("website_admin")
)
# Website builder: the website reads /public/site-layout and /public/client-packs (no login, work with the area off)
api_router.include_router(site_builder.public_router, prefix="/public", tags=["Public"])
api_router.include_router(
    site_builder.router,
    prefix="/admin/site-builder",
    tags=["Website builder"],
    dependencies=area("website_builder"),
)
# Roles (Part 3): /admin/roles, /admin/roles/people/{user_id}
api_router.include_router(roles.router, prefix="/admin", tags=["Roles"], dependencies=area("roles"))
# Settings > Background jobs (plan B): /admin/jobs. Settings have no area switch
api_router.include_router(jobs.router, prefix="/admin", tags=["Background jobs"])
api_router.include_router(chat.router, prefix="/chat", tags=["Chat"], dependencies=area("chat"))
# Super admin > Manage KJS Bot (bot.manage); talking to the bot is in chat.router
api_router.include_router(bot.router, prefix="/bot", tags=["KJS Bot"], dependencies=area("bot"))
# Announcements to all staff: sending needs announcements.send, reading is for whoever it was sent to
api_router.include_router(
    announcements.router, prefix="/announcements", tags=["Announcements"], dependencies=area("announcements")
)
# The live connection has no Request, so a route dependency would break it: it checks the area itself
api_router.include_router(chat.ws_router, prefix="/chat", tags=["Chat"])
# Server to server (X-Api-Key, no login): the laptop-monitoring server polls it. The router checks the key and
# the `monitoring` area itself. Nginx refuses /api/v1/integrations/ from outside.
api_router.include_router(monitoring_link.router, prefix="/integrations/monitoring", tags=["Monitoring feed"])
# The KJS lead platform (R146): signed calls, no login; the router checks the signature and the `lead_agent` area
api_router.include_router(lead_agent.router, prefix="/integrations/lead-agent", tags=["Lead agent"])
api_router.include_router(lead_agent.staff_router, prefix="/lead-agent", tags=["Lead agent"])
# Lead harvesting: the lead platform worked from the portal (each call passed on as the person; area + permissions)
api_router.include_router(
    lead_harvest.router, prefix="/lead-harvest", tags=["Lead harvesting"], dependencies=area("lead_harvest")
)
api_router.include_router(
    monitoring.router, prefix="/monitoring", tags=["Laptop monitoring"], dependencies=area("monitoring")
)
# The live stream checks login and the area itself, with a short DB session (a route dependency would hold one)
api_router.include_router(monitoring.stream_router, prefix="/monitoring", tags=["Laptop monitoring"])
# The Employees window on the attendance page (lists, trees, the Manage tab): people_service
api_router.include_router(people.router, prefix="/people", tags=["People"], dependencies=area("people"))
# The office TV screen: Super admin > Manage dashboard (screen.manage); the TV's own routes (pairing, numbers) check
# the switch and the TV's key themselves (a TV has no account)
api_router.include_router(
    screen.router, prefix="/screen", tags=["Office TV screen"], dependencies=area("screen")
)
api_router.include_router(screen.tv_router, prefix="/screen", tags=["Office TV screen"])
