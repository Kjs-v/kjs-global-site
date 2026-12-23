// The KJS Bot button on the portal's pages (features/chat/botSpot.ts) and its message list (features/chat/messageList.ts).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

const { botSpot } = await load('features/chat/botSpot');
const { catchUp, replace, upsert } = await load('features/chat/messageList');
const msg = (id, body = `m${id}`, extra = {}) => ({ id, body, ...extra });
const ids = (list) => list.map((m) => m.id);

test('bot button: in the corner, above a page\'s own bottom bar, and not on the Chat page', () => {
  assert.equal(botSpot('/employee/dashboard'), 'corner');
  assert.equal(botSpot('/admin/leads-hub'), 'corner');
  assert.equal(botSpot('/employee/attendance'), 'above-bar');
  assert.equal(botSpot('/admin/ticket-settings'), 'above-bar');
  assert.equal(botSpot('/employee/chat'), 'none');
});

test('bot button: the same with a language in the address, and never by half a name', () => {
  assert.equal(botSpot('/en/employee/chat'), 'none');
  assert.equal(botSpot('/hi/employee/attendance'), 'above-bar');
  assert.equal(botSpot('/employee/chatter'), 'corner');
  assert.equal(botSpot('/admin/ticket-settings-old'), 'corner');
});

test('bot window: a push and the answer to my own send give one message, in order', () => {
  const list = upsert(upsert([msg(1)], msg(3)), msg(2));
  assert.deepEqual(ids(upsert(list, msg(3))), [1, 2, 3]);
});

test('bot window: an edit of a message that is not on screen adds nothing', () => {
  assert.deepEqual(ids(replace([msg(5)], msg(2, 'edited'))), [5]);
});

test('bot window catch-up: missed messages are added, older ones kept', () => {
  const now = { list: [msg(1), msg(2)], more: true, seen: 2 };
  const out = catchUp(now, { messages: [msg(2, 'edited'), msg(3)], has_more: true });
  assert.deepEqual(ids(out.list), [1, 2, 3]);
  assert.equal(out.list[1].body, 'edited');
  assert.deepEqual([out.more, out.seen], [true, 3]);
});

test('bot window catch-up: missed more than a page starts again, never a hidden hole', () => {
  const out = catchUp({ list: [msg(1), msg(2)], more: false, seen: 2 }, { messages: [msg(60), msg(61)], has_more: true });
  assert.deepEqual(ids(out.list), [60, 61]);
  assert.equal(out.more, true, 'scrolling up loads what is between');
});

test('bot window catch-up: a message I sent after a long drop does not hide the hole before it', () => {
  const now = { list: [msg(100), msg(171)], more: false, seen: 100 }; // 101 to 170 were missed, 171 is mine
  const out = catchUp(now, { messages: [msg(123), msg(171), msg(172)], has_more: true });
  assert.deepEqual(ids(out.list), [123, 171, 172]);
  assert.equal(out.more, true);
});

test('bot window catch-up: an empty chat, and an empty answer (all deleted by the purge)', () => {
  assert.deepEqual(catchUp({ list: [], more: false, seen: 0 }, { messages: [msg(1)], has_more: false }), { list: [msg(1)], more: false, seen: 1 });
  assert.deepEqual(ids(catchUp({ list: [msg(1)], more: false, seen: 1 }, { messages: [], has_more: false }).list), [1]);
});

const { botLine } = await load('features/chat/bot');
const NOW = Date.parse('2026-12-24T10:00:00Z');
const line = (sender_id, secondsAgo) => botLine({ sender_id, created_at: new Date(NOW - secondsAgo * 1000).toISOString() }, 5, NOW);

test('bot line: typing only while my own question waits, else the AI notice', () => {
  assert.equal(line(5, 3), 'KJS Bot is typing…');
  assert.match(line(null, 3), /Uses AI/);
  assert.match(line(5, 120), /Uses AI/, 'an old question with no answer never shows typing for ever');
  assert.match(botLine(undefined, 5, NOW), /Uses AI/, 'an empty chat');
});
