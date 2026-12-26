// Holidays from a file: what the preview says about each row, and the sample file.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { goodRows, rowStatus, holidays, yearsOf, sampleHref } = await load('features/attendance/holiday-file');
const row = (more) => ({ text: '01/01/2027', day: '2027-01-01', name: 'New Year', skip: '', past: false, ...more });

test('holiday file: only rows with a date and no reason to skip are added', () => {
  const rows = [row(), row({ skip: 'Already added' }), row({ day: null, skip: 'Not a real date' }), row({ day: null })];
  assert.deepEqual(goodRows(rows), [{ day: '2027-01-01', name: 'New Year', past: false }]);
});

test('holiday file: each row says what will happen to it', () => {
  assert.deepEqual(rowStatus(row()), { tone: 'ok', text: 'Ready' });
  assert.deepEqual(rowStatus(row({ past: true })), { tone: 'warn', text: 'Ready, but in the past' });
  assert.deepEqual(rowStatus(row({ skip: 'Already added', past: true })), { tone: 'plain', text: 'Skipped: already added' });
  assert.deepEqual(rowStatus(row({ skip: 'Name is missing' })), { tone: 'bad', text: 'Skipped: name is missing' });
});

test('holiday file: words, years and the sample', () => {
  assert.deepEqual([holidays(1), holidays(5)], ['1 holiday', '5 holidays']);
  assert.deepEqual(yearsOf(['2027-01-01', '2026-10-02', '2027-12-25']), [2026, 2027]);
  const csv = decodeURIComponent(sampleHref(2027).split(',').slice(1).join(','));
  assert.equal(csv.split('\r\n')[0], 'Date,Name');
  assert.match(csv, /26\/01\/2027,Republic Day/);
});
