// HR's leave policies (features/attendance/hr/policy.ts): what the form sends, its words, and the year it draws.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { newDraft, missing, ruleOf, bodyOf, yearTotal, policyText, comesText, unusedText, yearOf, yearEnd } = await load('features/attendance/hr/policy');
const sum = (xs) => Math.round(xs.reduce((a, b) => a + b, 0) * 100) / 100;
const draft = (over = {}) => ({
  ...newDraft(), effective_from: '2027-01-01', start: '4', every: 'monthly', days: '1', timing: 'upfront', unused: 'carry', carry_limit: '5', carry_months: '3', ...over,
});
const rule = (over) => ruleOf(draft(over));

test('"1 a month" and "12 a year" are the same rule', () => {
  assert.equal(yearTotal(draft()), 12);
  assert.deepEqual(rule(), rule({ per: 'year', days: '12' }));
  assert.equal(rule({ days: '1.25' }).entitlement, 15);
  assert.equal(rule({ every: 'custom', months: [9, 3], days: '6' }).entitlement, 12);
});

test('every so many days: the server works out the year itself', () => {
  const d = draft({ every: 'days', every_days: '20', per: 'year' }); // `per` is not asked for here
  assert.equal(yearTotal(d), 18);
  assert.deepEqual([bodyOf(d).entitlement, bodyOf(d).every_days, bodyOf(d).credit_days], [null, 20, 1]);
  assert.deepEqual([rule().every_days, rule().credit_days], [null, null]);
  assert.equal(comesText(ruleOf(d)), '1 day every 20 days');
});

test('what does not belong to the choice made is left out', () => {
  const all = { carry_limit: '5', carry_months: '3', encash_limit: '4', next_year: false, months: [9, 3] };
  const got = (unused) => { const r = rule({ ...all, unused }); return [r.carry_limit, r.carry_expires_months, r.encash_limit, r.pay_next_year]; };
  assert.deepEqual(got('expire'), [null, null, null, false]);
  assert.deepEqual(got('carry'), [5, 3, null, true]);
  assert.deepEqual(got('encash'), [null, null, 4, false]);
  assert.deepEqual(got('mix'), [5, 3, 4, true]);
  assert.deepEqual(rule(all).credit_months, []);
  assert.deepEqual(rule({ ...all, every: 'custom' }).credit_months, [3, 9]);
  assert.equal(rule({ carry_limit: '0' }).carry_limit, 0); // nothing is carried, not "no limit"
  assert.equal(rule({ carry_limit: '' }).carry_limit, null);
});

test('a rule that is not finished says what is missing', () => {
  assert.equal(missing(draft()), '');
  for (const [over, say] of [
    [{ every: '' }, /how often/], [{ days: '' }, /how many days/], [{ days: '-1' }, /how many days/], [{ every: 'days', every_days: '' }, /every how many/],
    [{ every: 'days', every_days: '1.5' }, /every how many/], [{ every: 'days', every_days: '366' }, /every how many/], [{ every: 'days', every_days: '20', days: '0' }, /how many days/],
    [{ every: 'custom' }, /one month/], [{ days: '100' }, /999/], [{ timing: '' }, /start or at the end/], [{ start: '' }, /leave year/], [{ unused: '' }, /unused/],
    [{ unused: 'mix', carry_limit: '' }, /carry on at most/], [{ carry_limit: '-2' }, /below 0/],
  ]) assert.match(missing(draft(over)), say, JSON.stringify(over));
  assert.equal(missing(draft({ days: '0' })), ''); // a type that gives nothing this year
});

test('a new version starts from the last one, except how many days', () => {
  const last = { ...rule({ unused: 'mix', encash_limit: '4', advance: true }), id: 1, leave_type_id: 2, effective_from: '2027-01-01' };
  const d = newDraft(last);
  assert.deepEqual([d.days, d.effective_from, d.every, d.unused, d.carry_limit, d.encash_limit, d.advance], ['', '', 'monthly', 'mix', '5', '4', true]);
});

test('a policy reads as a sentence', () => {
  assert.equal(policyText(rule()), '1 day every month, at the start; of the unused days up to 5 carry on for 3 months, the rest end. The leave year starts in April. Someone who joins midway gets a share.');
  assert.equal(comesText(rule({ per: 'year', days: '10' })), '10 days a year, given every month'); // never "0.83 every month"
  assert.equal(comesText(rule({ every: 'custom', months: [3, 9], days: '6' })), '12 days a year, in March and September');
  assert.equal(unusedText(rule({ unused: 'expire' })), 'unused days end with the year');
  assert.equal(unusedText(rule({ unused: 'encash' })), 'unused days are encashed');
  assert.equal(unusedText(rule({ unused: 'encash', encash_limit: '4' })), 'unused days are encashed up to 4, the rest end');
  assert.match(unusedText(rule({ unused: 'mix', carry_months: '', encash_limit: '4' })), /up to 5 carry on, the others are encashed up to 4, the rest end/);
  assert.match(policyText(rule({ unused: 'expire', next_year: false, prorate: false, advance: true })), /in full\. HR may give an advance\. Days that end never pay/);
});

test('the year: 12 months that add up', () => {
  assert.deepEqual(yearOf(rule()), Array(12).fill(1));
  assert.deepEqual(yearOf(rule({ every: 'quarterly', days: '3', timing: 'accrued' })), [0, 0, 3, 0, 0, 3, 0, 0, 3, 0, 0, 3]);
  assert.deepEqual(yearOf(rule({ every: 'custom', months: [3, 9], days: '6' })), [0, 0, 0, 0, 0, 6, 0, 0, 0, 0, 0, 6]); // the year starts in April
  for (const n of ['10', '7', '18', '0.05']) assert.equal(sum(yearOf(rule({ per: 'year', days: n }))), Number(n));
  for (const n of [1, 7, 20, 30, 45, 182, 183, 365]) for (const timing of ['upfront', 'accrued']) for (const start of ['1', '4', '12']) {
    const r = rule({ every: 'days', every_days: String(n), timing, start, days: n < 3 ? '1' : '2' });
    assert.equal(sum(yearOf(r)), r.entitlement, `${n} ${timing} ${start}`);
  }
  assert.equal(yearOf(rule({ every: 'days', every_days: '20', start: '1' }))[0], 2); // 1 and 21 January
});

test('the end of the year: nothing is lost or counted twice', () => {
  const end = (over) => yearEnd(rule({ per: 'year', days: '18', ...over }));
  assert.deepEqual(end({ unused: 'expire' }), { carried: 0, encashed: 0, ended: 18 });
  assert.deepEqual(end({ unused: 'carry' }), { carried: 5, encashed: 0, ended: 13 });
  assert.deepEqual(end({ unused: 'encash', encash_limit: '20' }), { carried: 0, encashed: 18, ended: 0 });
  assert.deepEqual(end({ unused: 'mix', encash_limit: '4' }), { carried: 5, encashed: 4, ended: 9 });
  assert.deepEqual(end({ unused: 'mix', encash_limit: '' }), { carried: 5, encashed: 13, ended: 0 });
  assert.deepEqual(end({ unused: 'mix', carry_limit: '20', encash_limit: '4' }), { carried: 18, encashed: 0, ended: 0 });
});
