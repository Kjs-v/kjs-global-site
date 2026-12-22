// Apply Leave: what the form sends, and the half-day label.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { leaveBody, halfLabel, leaveStatus, stepLine } = await load('features/attendance/leave');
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
