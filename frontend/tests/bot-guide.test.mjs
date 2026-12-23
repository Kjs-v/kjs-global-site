// KJS Bot's "Show me": handing a request to a page's form (shared/lib/guide.ts) and the ticket form's steps.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { startGuide, onGuide, onGuideStart } = await load('shared/lib/guide');
const { ticketSteps } = await load('features/tickets/guideSteps');
const guide = (id, form = 'new-ticket') => ({ form, id, values: {} });

test('guide: given to the page when it opens, once only', () => {
  const got = [];
  startGuide(guide(1), 1000);
  onGuide('other', (g) => got.push(['other', g.id]), 2000)();
  onGuide('new-ticket', (g) => got.push(g.id), 2000)();
  onGuide('new-ticket', (g) => got.push(g.id), 2000)();
  assert.deepEqual(got, [1]);
});

test('guide: given at once to a page that is open, not to one that was closed', () => {
  const got = [];
  onGuide('new-ticket', () => got.push('closed page'))();
  const stop = onGuide('new-ticket', (g) => got.push(g.id));
  startGuide(guide(2));
  startGuide(guide(3));
  stop();
  assert.deepEqual(got, [2, 3]);
  onGuide('new-ticket', () => got.push('again'))();
  assert.deepEqual(got, [2, 3]);
});

test('guide: a page opened much later starts nothing', () => {
  const got = [];
  startGuide(guide(4), 0);
  onGuide('new-ticket', (g) => got.push(g.id), 61_000)();
  onGuide('new-ticket', (g) => got.push(g.id), 1000)();
  assert.deepEqual(got, []);
});

test('guide: the bot window hears that one started', () => {
  let n = 0;
  const stop = onGuideStart(() => { n += 1; });
  startGuide(guide(5));
  stop();
  startGuide(guide(6));
  assert.equal(n, 1);
});

const settings = { severities: [{ key: 'High' }, { key: 'Low' }], types: [{ key: 'Incident' }], projects: [{ key: 'Portal' }] };
const people = [{ id: 7, name: 'Asha' }];
const values = { title: 'Printer is broken', description: 'It prints nothing since morning', severity: 'High', kind: 'Incident', project: 'Portal', assignee_id: 7 };

test('ticket steps: every field in the order of the form; no assignee, no step', () => {
  assert.deepEqual(ticketSteps(values, settings, people).map((s) => [s.field, s.value]), [
    ['title', 'Printer is broken'], ['description', 'It prints nothing since morning'], ['severity', 'High'],
    ['kind', 'Incident'], ['project', 'Portal'], ['assignee', 7],
  ]);
  assert.equal(ticketSteps({ ...values, assignee_id: null }, settings, people).length, 5);
});

test('ticket steps: something that is gone, or odd values, are left to the person', () => {
  const steps = ticketSteps({ ...values, severity: 'Huge', project: 5, assignee_id: 99, title: null }, settings, people);
  assert.deepEqual(steps.filter((s) => s.value === null).map((s) => s.field), ['title', 'severity', 'project', 'assignee']);
  assert.ok(ticketSteps({}, settings, []).every((s) => s.value === null));
});
