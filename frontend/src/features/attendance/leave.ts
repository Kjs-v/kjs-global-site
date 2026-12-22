// Leave form and labels: small helpers without React (tests/leave.test.mjs).
import type { LeaveRequest, LeaveStep } from './api';

/** "first half" / "second half"; an old request without one: "". */
export const halfName = (session: string | null | undefined): string =>
  session === 'first_half' ? 'first half' : session === 'second_half' ? 'second half' : '';

/** "Half day (first half)", or just "Half day" when the half is not known. */
export function halfLabel(session: string | null | undefined): string {
  const name = halfName(session);
  return name ? `Half day (${name})` : 'Half day';
}

/** What Apply Leave sends. A half day is one day: its end date is the start date, whatever the hidden End Date says. */
export function leaveBody(f: Record<string, string>) {
  const half = f.is_half_day === 'on';
  return {
    leave_type: f.leave_type,
    start_date: f.start_date,
    end_date: half ? f.start_date : f.end_date,
    reason: f.reason,
    is_half_day: half,
    half_day_session: half ? f.half_day_session || null : null,
  };
}

type Steps = Pick<LeaveRequest, 'status' | 'stage' | 'steps'>;

/** Where a request is, in words: two approvals, the manager and then HR. */
export function leaveStatus(l: Steps): string {
  if (l.status === 'approved') return 'Fully approved';
  if (l.status === 'cancelled') return 'Cancelled';
  if (l.status === 'rejected') return l.stage === 'manager' ? 'Rejected by the manager' : 'Rejected by HR';
  if (l.stage === 'manager') return 'Waiting for the manager';
  return l.steps.some((s) => s.step === 'manager' && s.decision === 'approved') ? 'Manager approved, waiting for HR' : 'Waiting for HR';
}

/** One step as a line: "Manager: approved by Asha". */
export function stepLine(s: LeaveStep): string {
  const who = s.step === 'manager' ? 'Manager' : 'HR';
  if (s.decision === 'skipped') return `${who}: skipped, no manager`;
  if (s.decision === 'reassigned') return `${who}: given to ${s.to ?? 'someone else'} by ${s.by ?? 'HR'}`;
  return `${who}: ${s.decision}${s.by ? ` by ${s.by}` : ''}`;
}
