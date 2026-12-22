// Leave form and labels: small helpers without React (tests/leave.test.mjs).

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
