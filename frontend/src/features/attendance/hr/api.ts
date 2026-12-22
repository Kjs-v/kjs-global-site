// HR's leave page: what the API answers, and small helpers without React (tests/leave.test.mjs).
import type { LeaveBalance, LeaveSplit } from '../api';

export type LeaveType = {
  id: number; code: string; name: string; paid: boolean; half_day: boolean; needs_document: boolean; archived: boolean;
  departments: string[]; min_service_months: number; sort_order: number;
};
export type Policy = {
  id: number; leave_type_id: number; effective_from: string; entitlement: number; cycle_start_month: number;
  credit_every: 'monthly' | 'quarterly' | 'half_yearly' | 'yearly' | 'custom'; credit_months: number[];
  timing: 'upfront' | 'accrued'; prorate: boolean; unused: 'carry' | 'expire' | 'encash';
  carry_limit: number | null; carry_expires_months: number | null; allow_advance: boolean;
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

export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
export const EVERY: Record<Policy['credit_every'], string> = {
  monthly: 'every month', quarterly: 'every 3 months', half_yearly: 'every 6 months', yearly: 'once a year', custom: 'in the months you pick',
};

/** A policy in one sentence. */
export function policyText(p: Policy): string {
  const when = p.credit_every === 'custom' ? `in ${p.credit_months.map((m) => MONTHS[m - 1]).join(', ')}` : EVERY[p.credit_every];
  const unused = p.unused === 'expire' ? 'Unused days end with the year.' : p.unused === 'encash' ? 'Unused days are encashed.'
    : `Unused days are carried on${p.carry_limit != null ? `, at most ${p.carry_limit}` : ''}${p.carry_expires_months ? `, for ${p.carry_expires_months} months` : ''}.`;
  return `${p.entitlement} days a year from ${MONTHS[p.cycle_start_month - 1]}, given ${when}, at the ${p.timing === 'upfront' ? 'start' : 'end'} of the period. ${unused}`
    + `${p.prorate ? ' Someone who joins midway gets a share.' : ' Someone who joins midway gets it in full.'}${p.allow_advance ? ' HR may give an advance.' : ''}`;
}

/** The policy form as the API wants it. Fields that don't belong to the choice made are left out. */
export function policyBody(f: FormData) {
  const num = (k: string) => (f.get(k) ? Number(f.get(k)) : null);
  const every = String(f.get('credit_every'));
  const carry = f.get('unused') === 'carry';
  return {
    effective_from: f.get('effective_from'), entitlement: Number(f.get('entitlement')), cycle_start_month: Number(f.get('cycle_start_month')),
    credit_every: every, credit_months: every === 'custom' ? f.getAll('credit_months').map(Number) : [],
    timing: f.get('timing'), prorate: f.get('prorate') === 'on', unused: f.get('unused'),
    carry_limit: carry ? num('carry_limit') : null, carry_expires_months: carry ? num('carry_expires_months') : null,
    allow_advance: f.get('allow_advance') === 'on',
  };
}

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
