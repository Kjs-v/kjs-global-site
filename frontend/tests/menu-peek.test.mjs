// The portal menu that slides out for the mouse, and the pin that keeps it open (shells/portal/menu-peek.ts).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { follow, shouldOpen, isOutside, staysOut, readPinned, savePinned } = await load('menu-peek');
/** Moves the mouse through these [x, y, ms] points: does the menu open at the end? */
const opens = (...points) => shouldOpen(points.reduce((trail, [x, y, t]) => follow(trail, { x, y, t }), []));

test('the left edge opens the menu, however slowly the mouse gets there', () => {
  assert.equal(opens([30, 400, 0], [10, 400, 500], [0, 400, 1000]), true);
  assert.equal(opens([30, 400, 0], [10, 400, 500]), false, 'near the edge is not the edge');
  assert.equal(shouldOpen([]), false);
});

test('a fast move to the left opens it before the edge; a slow one, one far away, or up and down does not', () => {
  assert.equal(opens([500, 400, 0], [300, 405, 30], [120, 410, 60]), true);
  assert.equal(opens([500, 400, 0], [300, 400, 400], [120, 400, 800]), false, 'slow');
  assert.equal(opens([1200, 400, 0], [900, 400, 30], [600, 400, 60]), false, 'fast, but in the middle of the page');
  assert.equal(opens([300, 900, 0], [120, 300, 60]), false, 'mostly upwards');
  assert.equal(opens([0 + 20, 400, 0], [150, 400, 30]), false, 'to the right');
  assert.equal(opens([500, 100, 0], [40, 22, 60]), false, 'hurrying to the menu button in the top bar');
});

test('on the menu, and a little next to it, counts as on it', () => {
  assert.deepEqual([0, 239, 250, 300].map(isOutside), [false, false, false, true]);
});

test('unpinned: only a mouse keeps the menu out, as only a mouse rests on it', () => {
  assert.equal(staysOut('mouse'), true);
  assert.deepEqual(['touch', 'pen', '', undefined].map(staysOut), [false, false, false, false], "'' = keyboard, undefined = older browser");
});

test('the pin is remembered; blocked storage means not pinned, never an error', () => {
  const kept = new Map();
  const store = () => ({ getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) });
  assert.equal(readPinned(store), false, 'a new person: hidden');
  savePinned(store, true);
  assert.equal(readPinned(store), true);
  savePinned(store, false);
  assert.equal(readPinned(store), false);
  const blocked = () => { throw new Error('blocked'); };
  savePinned(blocked, true);
  assert.equal(readPinned(blocked), false);
});
