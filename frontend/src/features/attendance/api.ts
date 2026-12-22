import type { OpenMeeting } from '@/features/meetings/meetings';

// Attendance: punches, the week and month views, regularizations, holidays, shifts and leave.

type PunchItem = { id?: number; type: string; time: string; notes?: string | null; at?: string };
export type Today = {
  day: string; check_in: string | null; check_out: string | null; status: string | null;
  hours: number; shift: string; shift_name?: string; shift_code?: string; is_available: boolean;
  is_checked_in?: boolean; punches?: PunchItem[]; on_break_since?: string | null;
  meeting?: OpenMeeting | null;
};
type WeekDay = {
  day: string; state: string; check_in: string | null; check_out: string | null;
  hours: number; working_day: boolean; is_checked_in?: boolean; punches?: PunchItem[]; break_minutes?: number;
};
export type Week = { week_start: string; days: WeekDay[]; summary: Record<string, number>; total_hours: number };
export type Regularization = {
  id: number; user_id: number; user_name: string; day: string; check_in: string; check_out: string | null;
  reason: string; status: 'pending' | 'approved' | 'rejected'; created_at: string;
};
export type Holiday = { id: number; day: string; name: string };

export type Shift = {
  id: number; name: string; code: string; start_time: string; end_time: string; is_night_shift: boolean; is_active?: boolean;
};

type MonthDay = {
  day: string; day_num: number; weekday: number; state: string;
  check_in: string | null; check_out: string | null; hours: number; working_day: boolean; source: string | null; break_minutes?: number;
};

export type MonthView = {
  year: number; month: number; month_name: string; user_id: number; user_name: string;
  shift: { name: string; code: string; hours: string };
  days: MonthDay[]; summary: Record<string, number>; total_hours: number; working_days: number;
};

/** The team report (GET /attendance/report): one page of days, and everyone's totals. The Excel has the same rows. */
export type TeamReport = {
  page: number; pages: number; total: number;
  detail: {
    user_id: number; name: string; email: string; day: string; shift: string; check_in: string | null; check_out: string | null;
    hours: number; state: string; source: string | null; break_minutes: number;
  }[];
  summary: {
    user_id: number; name: string; email: string; present: number; leave: number; absent: number; total_hours: number; avg_hours: number;
  }[];
};

/** What happened at one step of a leave request (services/leave/approval.py). */
export type LeaveStep = {
  step: 'manager' | 'hr'; decision: 'approved' | 'rejected' | 'skipped' | 'reassigned';
  by: string | null; to: string | null; comment: string; at: string;
};

export type LeaveRequest = {
  id: number; user_id: number; user_name: string; leave_type: string;
  start_date: string; end_date: string; is_half_day: boolean; half_day_session: string | null;
  reason: string; status: 'pending' | 'approved' | 'rejected' | 'cancelled'; working_days: number;
  decided_by?: number; decided_at?: string; rejection_reason?: string; created_at?: string;
  stage: 'manager' | 'hr'; // the step it waits at, or was decided at
  steps: LeaveStep[]; waiting_for: string | null; can_decide: boolean; can_reassign: boolean;
};
