// HR's leave page: what the API answers, and small helpers without React (tests/leave.test.mjs).
import type { LeaveBalance, LeaveSplit } from '../api';

export type LeaveType = {
  id: number; code: string; name: string; paid: boolean; half_day: boolean; needs_document: boolean; archived: boolean;
  departments: string[]; min_service_months: number; sort_order: number;
};
export type Policy = {
  id: number; leave_type_id: number; effective_from: string; entitlement: number; cycle_start_month: number;
  credit_every: 'monthly' | 'quarterly' | 'half_yearly' | 'yearly' | 'custom' | 'days'; credit_months: number[];
  every_days: number | null; credit_days: number | null; // 'days' only: so many days for every so many days
  timing: 'upfront' | 'accrued'; prorate: boolean; unused: 'carry' | 'expire' | 'encash' | 'mix';
  carry_limit: number | null; carry_expires_months: number | null; encash_limit: number | null; allow_advance: boolean; pay_next_year: boolean;
};
export type PersonBalance = {
  id: number; name: string; employee_code: string; department: string; joined_on: string | null; manager_id: number | null; balances: LeaveBalance[];
};
export type People = { departments: string[]; people: PersonBalance[] };
export type Away = {
  id: number; user_id: number; name: string; department: string; type: string; start_date: string; end_date: string;
  is_half_day: boolean; half_day_session: string | null; status: 'approved' | 'pending'; working_days: number;
};
export type ReportRow = {
  id: number; employee_code: string; name: string; department: string; manager: string | null; type: string; start_date: string; end_date: string;
  half: string | null; status: string; days: number; split: LeaveSplit | null;
};
export type ReportBalance = {
  user_id: number; employee_code: string; name: string; department: string; type: string; balance: number;
  given: number; carried: number; leave: number; waiting: number; by_hand: number; ended: number; encashed: number;
};
export type Failed = { user_id: number; name: string };
export type Run = { day: string; people: number; credits: number; days: number; failed: Failed[] };
export type Preview = {
  day: string; failed: Failed[]; no_joining_date: string[]; no_policy: string[];
  rows: { user_id: number; name: string; type: string; days: number; on: string; ends: string | null; until: string }[];
};

/** A new key for a form: the same form sent twice counts once. */
export const formKey = (): string => crypto.randomUUID();

/** People somebody reports to, by name (the Manager filter). */
export function managersOf(people: PersonBalance[]): { id: number; name: string }[] {
  const bosses = new Set(people.map((p) => p.manager_id));
  return people.filter((p) => bosses.has(p.id)).map(({ id, name }) => ({ id, name }));
}

/** The types people have, code and name (every HR permission may read these; the types list itself needs leave.manage). */
export function typesOf(people: PersonBalance[]): { code: string; name: string }[] {
  return [...new Map(people.flatMap((p) => p.balances.map((b) => [b.code, b.name] as const))).entries()].map(([code, name]) => ({ code, name }));
}
