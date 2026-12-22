"""The shape of config/leave.ini: technical limits of leave balances. How many days people get is in the leave policies
(HR edits them in the portal), never here."""

from pydantic import BaseModel, Field


class LeaveIni(BaseModel):
    ledger_page_size: int = Field(50, ge=10, le=200)  # rows per page of one person's leave history
    max_documents: int = Field(5, ge=1, le=20)  # per leave request
    expiry_notice_days: int = Field(30, ge=1, le=180)  # days before leave days end that their owner is told
    adjust_max_days: int = Field(60, ge=1, le=366)  # most days HR may add or take in one go (a typo like 100)
