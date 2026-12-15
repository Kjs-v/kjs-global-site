// The office TV screen: its small time and number helpers.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { hhmm, between, minutes, change, nextPage } = await load('features/screen/clock');

test('the clock shows office time, 24-hour', () => {
  const d = new Date('2026-12-15T15:04:00Z');
  assert.equal(hhmm(d, 'Asia/Kolkata'), '20:34');
  assert.equal(hhmm(new Date('2026-12-15T18:30:00Z'), 'Asia/Kolkata'), '00:00'); // midnight is 00, not 24
});

test('night hours: across midnight, same day, and never', () => {
  assert.equal(between('22:00', '21:00', '08:00'), true);
  assert.equal(between('03:00', '21:00', '08:00'), true);
  assert.equal(between('08:00', '21:00', '08:00'), false); // the end is not included
  assert.equal(between('12:00', '21:00', '08:00'), false);
  assert.equal(between('13:00', '12:00', '14:00'), true);
  assert.equal(between('12:00', '09:00', '09:00'), false); // the same time twice: never dims
});

test('minutes read as people say them', () => {
  assert.equal(minutes(12), '12 min');
  assert.equal(minutes(190), '3 h 10 min');
  assert.equal(minutes(null), '–');
  assert.equal(minutes(0), '0 min');
});

test('change vs last week: up, down, and nothing to compare', () => {
  assert.deepEqual(change(96, 73), { text: '▲ 32%', up: true });
  assert.deepEqual(change(50, 100), { text: '▼ 50%', up: false });
  assert.equal(change(5, 0), null); // never "▲ Infinity%"
});

test('pages rotate in order and start again; a page switched off is skipped', () => {
  assert.equal(nextPage(['today', 'sales', 'support'], 'today'), 'sales');
  assert.equal(nextPage(['today', 'sales', 'support'], 'support'), 'today');
  assert.equal(nextPage(['today', 'support'], 'sales'), 'today'); // sales was switched off meanwhile
  assert.equal(nextPage([], 'today'), null);
  assert.equal(nextPage(['today'], 'today'), 'today');
});
