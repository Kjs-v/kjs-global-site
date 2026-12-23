// Manage KJS Bot: what is typed as a limit, and what the page says about the AI.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { load } from './_load.mjs';

const { limitOf, aiState } = await load('features/botSettings/values');

test('a limit: empty is the standard number, a whole number in range counts, the rest is refused', () => {
  assert.equal(limitOf('', 1000), null);
  assert.equal(limitOf('  ', 1000), null);
  assert.equal(limitOf(' 50 ', 1000), 50);
  assert.equal(limitOf('1000', 1000), 1000);
  for (const bad of ['0', '1001', '-5', '1.5', '1e2', '0x10', 'ten', '5 0']) assert.equal(limitOf(bad, 1000), undefined, bad);
});

test('the AI reads as on only when key, switch and pause all say so', () => {
  const on = { key_set: true, open_to: 'admin', ai_on: true };
  assert.deepEqual(aiState(on), { tone: 'ok', text: 'On, for admins only' });
  assert.equal(aiState({ ...on, open_to: 'on' }).text, 'On, for all staff');
  for (const off of [{ key_set: false }, { open_to: 'off' }, { ai_on: false }]) assert.equal(aiState({ ...on, ...off }).tone, 'warn');
});
