// Apply Leave: what the form sends, and the half-day label.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { leaveBody, halfLabel, leaveStatus, stepLine, splitText, checkText, splitProblem, kindName } = await load('features/attendance/leave');
const form = { leave_type: 'casual', start_date: '2026-10-27', end_date: '2026-10-29', reason: 'Doctor', half_day_session: '' };

test('leave form: a half day sends its half, and ends the day it starts', () => {
  const b = leaveBody({ ...form, is_half_day: 'on', half_day_session: 'second_half' });
  assert.deepEqual([b.is_half_day, b.half_day_session, b.end_date], [true, 'second_half', '2026-10-27']);
  assert.equal(leaveBody({ ...form, end_date: '', is_half_day: 'on', half_day_session: 'first_half' }).end_date, '2026-10-27');
});

test('leave form: a full leave keeps its end date and never sends a half picked before unticking', () => {
  const b = leaveBody({ ...form, half_day_session: 'first_half' });
  assert.deepEqual([b.is_half_day, b.half_day_session, b.end_date], [false, null, '2026-10-29']);
});

test('half-day label: names the half, or just "Half day" for an old request without one', () => {
  assert.equal(halfLabel('first_half'), 'Half day (first half)');
  assert.equal(halfLabel('second_half'), 'Half day (second half)');
  assert.equal(halfLabel(null), 'Half day');
});

test('leave status: two approvals, in words', () => {
  const say = (status, stage, steps = []) => leaveStatus({ status, stage, steps });
  assert.equal(say('pending', 'manager'), 'Waiting for the manager');
  assert.equal(say('pending', 'hr', [{ step: 'manager', decision: 'approved' }]), 'Manager approved, waiting for HR');
  assert.equal(say('pending', 'hr', [{ step: 'manager', decision: 'skipped' }]), 'Waiting for HR'); // nobody approved it yet
  assert.equal(say('rejected', 'manager'), 'Rejected by the manager');
  assert.equal(say('rejected', 'hr'), 'Rejected by HR');
  assert.equal(say('approved', 'hr'), 'Fully approved');
  assert.equal(say('cancelled', 'manager'), 'Cancelled');
  assert.equal(stepLine({ step: 'manager', decision: 'reassigned', by: 'Hana', to: 'Zed' }), 'Manager: given to Zed by Hana');
  assert.equal(stepLine({ step: 'hr', decision: 'approved', by: null, to: null }), 'HR: approved');
});

test('leave: cancelling and new dates, in words', () => {
  assert.equal(leaveStatus({ status: 'approved', stage: 'hr', steps: [], cancel_asked: true }), 'Approved, HR decides about cancelling');
  const line = (decision, step = 'cancel') => stepLine({ step, decision, by: 'Hana', to: null });
  assert.equal(line('asked'), 'Asked HR to cancel it by Hana');
  assert.equal(line('rejected'), 'HR did not cancel it by Hana');
  assert.equal(line('approved'), 'Cancelled by Hana');
  assert.equal(line('replaced', 'hr'), 'Replaced by the new dates by Hana');
});

test('leave days: what is paid how, only when there is something to say', () => {
  assert.equal(splitText(undefined), ''); // balances have not started
  assert.equal(splitText({ paid: 3, unpaid: 0, advance: 0, short: 0 }), '');
  assert.equal(splitText({ paid: 1, unpaid: 0.5, advance: 2, short: 0 }), '1 day from the balance, 0.5 days unpaid, 2 days as an advance');
});

test('the form says what is short, and never that it can not be sent', () => {
  assert.equal(checkText(null), '');
  assert.equal(checkText({ counted: false, days: 0, covered: 0, short: 0 }), '');
  assert.match(checkText({ counted: true, days: 2, covered: 2, short: 0 }), /covers it/);
  assert.match(checkText({ counted: true, days: 3, covered: 1, short: 2 }), /can still send it.*other 2 days/);
});

test("HR's split must add up", () => {
  assert.equal(splitProblem(2, 1.5, 0.5), null);
  assert.equal(splitProblem(0.3, 0.1, 0.2), null); // no float trouble
  for (const [u, a] of [[1, 0], [2, 1], [3, -1], [NaN, 2]]) assert.ok(splitProblem(2, u, a), `${u} ${a}`);
});

test('every kind of ledger row has a name', () => {
  for (const k of ['auto_credit', 'manual_credit', 'carry_forward', 'manual_debit', 'reserve', 'release', 'deduct', 'reversal', 'expiry', 'encashment']) assert.notEqual(kindName(k), k);
  assert.equal(kindName('new_kind'), 'new_kind');
});

// ---------- HR's leave page (features/attendance/hr/api.ts) ----------
const { policyText, policyBody, managersOf, typesOf } = await load('features/attendance/hr/api');
const policy = {
  effective_from: '2027-01-01', entitlement: 12, cycle_start_month: 4, credit_every: 'monthly', credit_months: [], timing: 'upfront',
  prorate: true, unused: 'carry', carry_limit: 5, carry_expires_months: 3, allow_advance: false,
};

test('a policy reads as a sentence', () => {
  assert.match(policyText(policy), /^12 days a year from April, given every month, at the start of the period\. Unused days are carried on, at most 5, for 3 months\./);
  assert.match(policyText({ ...policy, credit_every: 'custom', credit_months: [3, 9], timing: 'accrued', unused: 'expire', prorate: false }), /in March, September, at the end.*end with the year.*in full/);
});

test('the policy form leaves out what does not belong to the choice made', () => {
  const f = new FormData();
  for (const [k, v] of Object.entries({ ...policy, prorate: 'on', credit_months: 3 })) if (v !== false) f.append(k, String(v));
  assert.deepEqual(policyBody(f), { ...policy, credit_months: [] }); // months only for custom
  f.set('unused', 'expire');
  assert.deepEqual([policyBody(f).carry_limit, policyBody(f).carry_expires_months], [null, null]);
  f.set('credit_every', 'custom');
  f.append('credit_months', '9');
  assert.deepEqual(policyBody(f).credit_months, [3, 9]);
  f.set('unused', 'carry');
  f.set('carry_limit', '0');
  assert.equal(policyBody(f).carry_limit, 0); // 0 = nothing is carried, not "no limit"
});

test("the report's filters: managers are the people somebody reports to, types are listed once", () => {
  const people = [
    { id: 1, name: 'Amy', manager_id: 2, balances: [{ code: 'casual', name: 'Casual' }] },
    { id: 2, name: 'Mia', manager_id: null, balances: [{ code: 'casual', name: 'Casual' }, { code: 'sick', name: 'Sick' }] },
    { id: 3, name: 'Zed', manager_id: 99, balances: [] }, // their manager is not active any more
  ];
  assert.deepEqual(managersOf(people), [{ id: 2, name: 'Mia' }]);
  assert.deepEqual(typesOf(people).map((t) => t.code), ['casual', 'sick']);
});
