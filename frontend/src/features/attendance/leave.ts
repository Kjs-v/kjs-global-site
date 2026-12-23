// Leave form and labels: small helpers without React (tests/leave.test.mjs).
import type { LeaveCheck, LeaveRequest, LeaveSplit, LeaveStep } from './api';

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

type Steps = Pick<LeaveRequest, 'status' | 'stage' | 'steps'> & { cancel_asked?: boolean };

/** Where a request is, in words: two approvals, the manager and then HR. */
export function leaveStatus(l: Steps): string {
  if (l.status === 'approved') return l.cancel_asked ? 'Approved, HR decides about cancelling' : 'Fully approved';
  if (l.status === 'cancelled') return 'Cancelled';
  if (l.status === 'rejected') return l.stage === 'manager' ? 'Rejected by the manager' : 'Rejected by HR';
  if (l.stage === 'manager') return 'Waiting for the manager';
  return l.steps.some((s) => s.step === 'manager' && s.decision === 'approved') ? 'Manager approved, waiting for HR' : 'Waiting for HR';
}

/** One step as a line: "Manager: approved by Asha". */
export function stepLine(s: LeaveStep): string {
  const by = s.by ? ` by ${s.by}` : '';
  if (s.decision === 'replaced') return `Replaced by the new dates${by}`;
  if (s.step === 'cancel') {
    if (s.decision === 'asked') return `Asked HR to cancel it${by}`;
    return s.decision === 'rejected' ? `HR did not cancel it${by}` : `Cancelled${by}`;
  }
  const who = s.step === 'manager' ? 'Manager' : 'HR';
  if (s.decision === 'skipped') return `${who}: skipped, no manager`;
  if (s.decision === 'reassigned') return `${who}: given to ${s.to ?? 'someone else'} by ${s.by ?? 'HR'}`;
  return `${who}: ${s.decision}${s.by ? ` by ${s.by}` : ''}`;
}

/** "1 day", "0.5 days", "3 days". */
export const nDays = (n: number): string => `${n} ${n === 1 ? 'day' : 'days'}`;

/** How a counted request is paid for: "2 days paid, 1 day unpaid". "" = nothing to say (not counted, or all paid). */
export function splitText(s: LeaveSplit | undefined): string {
  if (!s || !(s.unpaid || s.advance || s.short)) return '';
  const parts = [[s.paid, 'from the balance'], [s.unpaid, 'unpaid'], [s.advance, 'as an advance'], [s.short, 'more than the balance']] as const;
  return parts.filter(([n]) => n > 0).map(([n, how]) => `${nDays(n)} ${how}`).join(', ');
}

/** What the form says before sending. Too few days never stop a request. */
export function checkText(c: LeaveCheck | null): string {
  if (!c?.counted || !c.days) return '';
  if (!c.short) return `${nDays(c.days)}: your balance covers it.`;
  return `${nDays(c.days)}: your balance covers ${nDays(c.covered)}. You can still send it: HR decides about the other ${nDays(c.short)}.`;
}

/** HR's split of the days the balance does not cover: null = fine, else what is wrong. */
export function splitProblem(short: number, unpaid: number, advance: number): string | null {
  if (unpaid < 0 || advance < 0 || Number.isNaN(unpaid + advance)) return 'Use numbers of 0 or more.';
  return Math.abs(unpaid + advance - short) < 0.001 ? null : `Unpaid and advance must add up to ${nDays(short)}.`;
}

const KINDS: Record<string, string> = {
  auto_credit: 'Added', manual_credit: 'Added by HR', carry_forward: 'Carried forward', manual_debit: 'Taken by HR',
  reserve: 'Asked for', release: 'Given back', deduct: 'Leave taken', reversal: 'Given back', expiry: 'Ended', encashment: 'Encashed',
};
/** A line of the leave history in words. */
export const kindName = (kind: string): string => KINDS[kind] ?? kind;
