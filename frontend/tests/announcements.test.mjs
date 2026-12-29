// Announcements: the check before the preview, and what the page says about who has read one.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { load } from './_load.mjs';

const { problem, progress, peopleWord } = await load('features/announcements/values');

test('nothing empty or too long gets to the preview', () => {
  assert.equal(problem({ title: 'Hi', body: 'Text' }, 20, 200), '');
  assert.match(problem({ title: '  ', body: 'Text' }, 20, 200), /title/);
  assert.match(problem({ title: 'Hi', body: ' \n ' }, 20, 200), /message/);
  assert.match(problem({ title: 'x'.repeat(21), body: 'Text' }, 20, 200), /20 characters/);
  assert.match(problem({ title: 'Hi', body: 'x'.repeat(201) }, 20, 200), /200 characters/);
});

test('the count is of the button when one was asked for, else of opening it', () => {
  const s = { people: 42, read: 30, acked: 12 };
  assert.equal(progress({ ...s, kind: 'read' }), 'Read by 30 of 42');
  assert.equal(progress({ ...s, kind: 'ack' }), 'Confirmed by 12 of 42 (30 opened it)');
  assert.equal(peopleWord(1), '1 person');
  assert.equal(peopleWord(0), '0 people');
});
