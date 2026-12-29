# Import every model here so Alembic autogenerate can see all tables.
from app.models.announcement import Announcement, AnnouncementPerson  # noqa: F401
from app.models.assignment import AssignmentItem  # noqa: F401
from app.models.attendance import Attendance, AttendancePunch, Regularization  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
from app.models.batch import Batch, BuyerRecord, RecordList  # noqa: F401
from app.models.bot_person import BotPerson  # noqa: F401
from app.models.bot_settings import BotSettings  # noqa: F401
from app.models.bot_usage import BotUsage  # noqa: F401
from app.models.breaks import Break  # noqa: F401
from app.models.calendar import Holiday  # noqa: F401
from app.models.catalog import Category, Product  # noqa: F401
from app.models.chat import ChatChannel, ChatMember, ChatMessage, ChatReaction  # noqa: F401
from app.models.complaint import Complaint  # noqa: F401
from app.models.config_override import ConfigOverride  # noqa: F401
from app.models.content import KokoChat, Offer, PartnerApplication, SiteText  # noqa: F401
from app.models.file import StoredFile  # noqa: F401
from app.models.hero import HeroSlide, HeroStat  # noqa: F401
from app.models.job_setting import JobSetting  # noqa: F401
from app.models.job_title import JobTitle  # noqa: F401
from app.models.koko_usage import KokoUsage  # noqa: F401
from app.models.lead import Lead, LeadNote  # noqa: F401
from app.models.leave import LeaveApproval, LeaveDay, LeaveRequest  # noqa: F401
from app.models.leave_ledger import (  # noqa: F401
    LeaveBalanceLock,
    LeaveLedger,
    LeavePolicy,
    LeaveSettings,
    LeaveType,
)
from app.models.meetings import Meeting  # noqa: F401
from app.models.monitoring_link import AttendanceEvent, MonitoringAlertSeen, MonitoringLinkState  # noqa: F401
from app.models.notification import Notification  # noqa: F401
from app.models.order_board import BoardMember, BoardPerson, BoardStep, OrderBoard  # noqa: F401
from app.models.protected_permission import ProtectedPermission  # noqa: F401
from app.models.role import Role  # noqa: F401
from app.models.screen import (  # noqa: F401
    ScreenDevice,
    ScreenEvent,
    ScreenPairing,
    ScreenPerson,
    ScreenSettings,
)
from app.models.sent_once import SentOnce  # noqa: F401
from app.models.shift import Shift  # noqa: F401
from app.models.showcase import ActivityLine, BrandPartner  # noqa: F401
from app.models.site_builder import ClientPack, SiteSection  # noqa: F401
from app.models.site_event import SiteEvent  # noqa: F401
from app.models.task import Task  # noqa: F401
from app.models.ticket import (  # noqa: F401
    Ticket,
    TicketAssignee,
    TicketComment,
    TicketEvent,
    TicketLink,
    TicketLinkMessage,
    TicketSettings,
)
from app.models.user import AvailabilityLog, User, UserSession  # noqa: F401
