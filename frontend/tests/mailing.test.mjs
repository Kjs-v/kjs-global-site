// Mailing: the Write tab's pure helpers (features/mailing/compose.ts), as they are.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const compose = await load('features/mailing/compose');

test('esc: the four HTML characters are escaped, the rest stays', () => {
  assert.equal(compose.esc(`<a href="x">Tom & 'Jerry'</a>`), `&lt;a href=&quot;x&quot;&gt;Tom &amp; 'Jerry'&lt;/a&gt;`);
  assert.equal(compose.esc(''), '');
});

test('fill: {{name}} and {{company}} everywhere, escaped unless asked not to, with the fallbacks', () => {
  assert.equal(compose.fill('Hi {{name}} of {{company}}, {{name}}', 'Asha', 'Sunrise'), 'Hi Asha of Sunrise, Asha');
  assert.equal(compose.fill('{{name}}|{{company}}', '', ''), 'Customer|');
  assert.equal(compose.fill('{{name}}', 'A&B', 'x'), 'A&amp;B');
  assert.equal(compose.fill('{{name}}', 'A&B', 'x', false), 'A&B');
});

test('addrs: split on commas, semicolons and spaces, lower case, no empties', () => {
  assert.deepEqual(compose.addrs(' A@x.com, b@Y.com;c@z.com\n\nd@w.com ,'), ['a@x.com', 'b@y.com', 'c@z.com', 'd@w.com']);
  assert.deepEqual(compose.addrs(''), []);
});

test('placeFiles: inside the email until the cap, then links; a smaller later file can still go inside', () => {
  const f = (id, size) => ({ id, filename: `f${id}`, size, url: '' });
  const out = compose.placeFiles([f(1, 6), f(2, 5), f(3, 4), f(4, 1)], 10);
  assert.deepEqual(out.map((x) => [x.id, x.inside]), [[1, true], [2, false], [3, true], [4, false]]);
  assert.deepEqual(compose.placeFiles([f(1, 10)], 10).map((x) => x.inside), [true]); // exactly the cap fits
  assert.deepEqual(compose.placeFiles([], 10), []);
});

test('the starting text uses {{name}} and SHOW_COMPANIES is 4', () => {
  assert.ok(compose.TEMPLATE.startsWith('Dear {{name}},'));
  assert.equal(compose.SHOW_COMPANIES, 4);
});
