// Chat @mentions, the portal session (remembered account, approvals signal), notification pop-ups and
// how long a confirmation stays.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

// ---------- Portal session: remembered account + approvals signal (PR #17 review) ----------
const session = await load('portal-session', 'function pokeUpdates() { globalThis.__pokes = (globalThis.__pokes ?? 0) + 1; }');

test('the remembered account is forgotten (login page, log out), so a new person never sees the old one', () => {
  const A = { id: 1, name: 'A', email: 'a@kjsindia.com', role: 'admin', permissions: [] };
  session.rememberAccount(A, session.accountEpoch());
  assert.equal(session.rememberedAccount()?.name, 'A');
  session.forgetAccount();
  assert.equal(session.rememberedAccount(), null);
});

test('a "who am I" answer asked before a log out cannot bring the old account back (PR #17 review)', () => {
  const A = { id: 1, name: 'A', email: 'a@kjsindia.com', role: 'admin', permissions: [] };
  const askedAt = session.accountEpoch(); // the question leaves
  session.forgetAccount(); // log out while it is on its way
  session.rememberAccount(A, askedAt); // the slow answer arrives
  assert.equal(session.rememberedAccount(), null);
});

test('approvalsChanged() asks for updates at once (the sidebar badge drops now, not in 30 s)', () => {
  globalThis.__pokes = 0;
  session.approvalsChanged();
  assert.equal(globalThis.__pokes, 1);
});

// ---------- chat: @mentions shown in bold ----------
const { mentionParts, mentionIds } = await load('chat', 'const useEffect = () => {}; const useRef = () => ({}); const useState = (v) => [v, () => {}]; const api = async () => ({});');

test('mentionParts marks each @Name, longest names first ("Ram" inside "Ram Kumar")', () => {
  assert.deepEqual(mentionParts('hi @Ram Kumar and @Ram', ['Ram', 'Ram Kumar']), [
    { text: 'hi ', mention: false }, { text: '@Ram Kumar', mention: true },
    { text: ' and ', mention: false }, { text: '@Ram', mention: true },
  ]);
});

test('mentionParts leaves text without mentions alone, and names with regex characters are safe', () => {
  assert.deepEqual(mentionParts('no one here', []), [{ text: 'no one here', mention: false }]);
  assert.deepEqual(mentionParts('ask @A.B (x)', ['A.B (x)']), [{ text: 'ask ', mention: false }, { text: '@A.B (x)', mention: true }]);
  assert.deepEqual(mentionParts('mail AxB', ['A.B']), [{ text: 'mail AxB', mention: false }]);
});

test('mentionParts: a name must end where the match ends ("@Ramesh" is not "@Ram"; Hindi vowel signs)', () => {
  assert.deepEqual(mentionParts('hi @Ramesh', ['Ram']), [{ text: 'hi @Ramesh', mention: false }]);
  assert.deepEqual(mentionParts('@Ram, ok?', ['Ram']), [{ text: '@Ram', mention: true }, { text: ', ok?', mention: false }]);
  assert.deepEqual(mentionParts('@राम ji', ['राम']), [{ text: '@राम', mention: true }, { text: ' ji', mention: false }]);
  assert.deepEqual(mentionParts('@रामा ji', ['राम']), [{ text: '@रामा ji', mention: false }]); // "ा" continues the word
});

test('mentionIds: only the people really mentioned (the ids sent to the server)', () => {
  const people = [{ id: 1, name: 'Ram' }, { id: 2, name: 'Ram Kumar' }, { id: 3, name: 'Meena' }];
  assert.deepEqual(mentionIds('hi @Ram Kumar', people), [2]);
  assert.deepEqual(mentionIds('@Ram and @Ram Kumar', people), [1, 2]);
  assert.deepEqual(mentionIds('@Ramesh @Meena!', people), [3]);
  assert.deepEqual(mentionIds('no mentions', people), []);
});

// ---------- pop-ups for new notifications ----------
const { createPopups, isUrgent } = await load('notice-popups');
const note = (id, kind = 'lead.assigned') => ({ id, kind, title: `n${id}`, body: '', link: '/x', read: false, created_at: '' });
const ids = (p) => p.shown.map((n) => n.id);
const memory = () => { const all = new Set(); return { has: (id) => all.has(id), add: (xs) => xs.forEach((x) => all.add(x)) }; };

test('pop-ups: what was unread at login stays in the bell, what comes later pops up once', () => {
  const p = createPopups(memory(), 3);
  assert.deepEqual(ids(p.update([note(2), note(1)])), []);
  assert.deepEqual(ids(p.update([note(3), note(2), note(1)])), [3]);
  assert.deepEqual(ids(p.update([note(3), note(2), note(1)])), [3]); // not twice
  assert.deepEqual(ids(p.close(3)), []);
  assert.deepEqual(ids(p.update([note(3), note(2), note(1)])), []); // closed: not again
});

test('pop-ups: at most max, the rest are counted, and the count goes with the last one', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  const v = p.update([5, 4, 3, 2, 1].map((i) => note(i)));
  assert.deepEqual([ids(v), v.more], [[5, 4, 3], 2]);
  p.close(5); p.close(4);
  assert.equal(p.close(3).more, 0);
});

test('pop-ups: read or settled elsewhere, it goes away', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  assert.deepEqual(ids(p.update([note(1, 'monitoring.lock.requested')])), [1]);
  assert.deepEqual(ids(p.update([])), []);
});

test('pop-ups: an urgent one is never pushed out by ordinary ones', () => {
  const p = createPopups(memory(), 2);
  p.update([]);
  const urgent = note(1, 'monitoring.lock.requested');
  assert.ok(isUrgent(urgent) && !isUrgent(note(2)));
  p.update([urgent]);
  assert.deepEqual(ids(p.update([note(4), note(3), note(2), urgent])), [1, 4]);
});

test('pop-ups: two tabs show one notification once', () => {
  const shared = memory();
  const a = createPopups(shared, 3), b = createPopups(shared, 3);
  a.update([]); b.update([]);
  assert.deepEqual(ids(a.update([note(7)])), [7]);
  assert.deepEqual(ids(b.update([note(7)])), []);
  assert.deepEqual(ids(b.update([note(8), note(7)])), [8]);
});

test('pop-ups: one read while another comes (the same count) still pops up', () => {
  const p = createPopups(memory(), 3);
  p.update([note(1)]);
  assert.deepEqual(ids(p.update([note(2)])), [2]);
});

// Review of #162
const urgentNote = (id) => note(id, 'monitoring.lock.requested');

test('pop-ups: more urgent ones than places: the rest wait for a place, longest waiting first', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  const v = p.update([4, 3, 2, 1].map(urgentNote));
  assert.deepEqual([ids(v), v.more], [[1, 2, 3], 1]);
  const w = p.close(1);
  assert.deepEqual([ids(w), w.more], [[2, 3, 4], 0]);
});

test('pop-ups: 30 newer ones never make an urgent one look read', () => {
  const p = createPopups(memory(), 3);
  p.update([]);
  p.update([urgentNote(1)]);
  const newest = Array.from({ length: 30 }, (_, i) => note(40 - i)); // a full list: 40..11
  assert.equal(ids(p.update(newest))[0], 1);
  assert.deepEqual(ids(p.update([note(40)])), [40]); // a short list without it: it was settled
});

test('pop-ups: the count drops when they are read elsewhere, and an old count never carries over', () => {
  const p = createPopups(memory(), 2);
  p.update([]);
  assert.equal(p.update([4, 3, 2, 1].map((i) => note(i))).more, 2);
  assert.equal(p.update([note(4), note(3), note(2)]).more, 1);
  const v = p.update([note(5)]); // all read as a new one comes
  assert.deepEqual([ids(v), v.more], [[5], 0]);
});

test('pop-ups: one saved late with a lower number still pops up', () => {
  const p = createPopups(memory(), 3);
  p.update([note(1)]);
  p.update([note(201), note(1)]);
  assert.deepEqual(ids(p.update([note(201), note(200), note(1)])), [201, 200]);
});

test('pop-ups: older ones hidden by a full first list never come up as new', () => {
  const p = createPopups(memory(), 3);
  p.update(Array.from({ length: 30 }, (_, i) => note(60 - i))); // 60..31; 30 and older exist but don't fit
  assert.deepEqual(ids(p.update([note(60), note(30), note(29)])), []);
});

// ---------- confirmations ----------
const { briefMs } = await load('brief');
test('a confirmation stays long enough to read, never for ever', () => {
  assert.equal(briefMs('Saved.'), 5000);
  assert.equal(briefMs('x'.repeat(100)), 8000);
  assert.equal(briefMs('x'.repeat(5000)), 12000);
  assert.equal(briefMs('Saved.', 3), 3000);
  assert.equal(briefMs('x'.repeat(5000), 30), 30000); // never shorter than the setting
});

// ---------- urgent monitoring notifications (notice-popups.ts isUrgent) ----------
test('a silent browser extension is urgent, like monitoring that looks switched off; another browser is not', () => {
  assert.deepEqual(['extension.silent', 'agent.tampered', 'browser.other'].map((k) => isUrgent({ kind: `monitoring.${k}` })), [true, true, false]);
});

// ---------- A mention gets attention: which new @mentions ring (features/notifications/attention.ts) ----------
const { createAttention, isMention, mentionTitle } = await load('attention');
const att = (over = {}) => ({ id: 1, kind: 'chat.mention', title: 't', body: '', link: '', read: false, created_at: '', ...over });
function rungMemory() { const had = new Set(); return { claim: (id) => (had.has(id) ? false : (had.add(id), true)) }; }

test('attention: only mentions ring, and only ones that came while the tab was open', () => {
  assert.ok(isMention({ kind: 'chat.mention' }) && isMention({ kind: 'ticket.mention' }));
  assert.ok(!isMention({ kind: 'leave.decided' }));
  const a = createAttention(rungMemory());
  assert.deepEqual(a.update([att({ id: 5 })]), { ring: false, waiting: 0 }); // already there at login: quiet
  assert.deepEqual(a.update([att({ id: 5 }), att({ id: 6, kind: 'leave.decided' })]), { ring: false, waiting: 0 });
  assert.deepEqual(a.update([att({ id: 5 }), att({ id: 7, kind: 'ticket.mention' })]), { ring: true, waiting: 1 });
  assert.deepEqual(a.update([att({ id: 5 }), att({ id: 7, kind: 'ticket.mention' })]), { ring: false, waiting: 1 }); // once
});

test('attention: a mention from a muted chat stays quiet (no chime, no shaking bell)', () => {
  const a = createAttention(rungMemory());
  a.update([]);
  assert.deepEqual(a.update([att({ id: 9, quiet: true })]), { ring: false, waiting: 0 });
});

test('attention: two tabs of one browser ring once, but both show it waiting', () => {
  const shared = rungMemory();
  const tab1 = createAttention(shared), tab2 = createAttention(shared);
  tab1.update([]); tab2.update([]);
  assert.deepEqual(tab1.update([att({ id: 3 })]), { ring: true, waiting: 1 });
  assert.deepEqual(tab2.update([att({ id: 3 })]), { ring: false, waiting: 1 });
});

test('attention: a tab that cannot play sound leaves the chime to one that can (never lost)', () => {
  const shared = rungMemory();
  const silent = createAttention(shared), clicked = createAttention(shared);
  silent.update([]); clicked.update([]);
  assert.deepEqual(silent.update([att({ id: 8 })], false), { ring: false, waiting: 1 }); // seen it first, can't play
  assert.deepEqual(clicked.update([att({ id: 8 })], true), { ring: true, waiting: 1 }); // still free: it rings here
});

test('attention: it stops waiting when the bell is opened or the mention is read elsewhere', () => {
  const a = createAttention(rungMemory());
  a.update([]);
  a.update([att({ id: 3 }), att({ id: 4 })]);
  assert.equal(a.update([att({ id: 4 })]).waiting, 1); // 3 was read in another tab
  assert.deepEqual(a.opened(), { ring: false, waiting: 0 });
  assert.equal(a.update([att({ id: 4 })]).waiting, 0); // opened: 4 doesn't come back
});

test('attention: a mention older than the first list never rings (a full list hides older ones)', () => {
  const a = createAttention(rungMemory());
  const full = Array.from({ length: 30 }, (_, i) => att({ id: 100 + i, kind: 'x.y' }));
  a.update(full);
  assert.deepEqual(a.update([...full.slice(1), att({ id: 50 })]), { ring: false, waiting: 0 });
  assert.equal(mentionTitle(2), '(2) You were mentioned');
});

// ---------- chat: initials, colours, search and times in the chat list (features/chat/people.ts) ----------
const chatPeople = await load('features/chat/people');

test('chat people: initials from first and last word, two letters for one word, never empty', () => {
  assert.equal(chatPeople.initials('Vineet Pandey'), 'VP');
  assert.equal(chatPeople.initials('  Kunal  Kumar Chaudhary '), 'KC');
  assert.equal(chatPeople.initials('asha'), 'AS');
  assert.equal(chatPeople.initials('TECHNICAL TEAM'), 'TT');
  assert.equal(chatPeople.initials('   '), '?');
});

test('chat people: the same person always gets the same colour', () => {
  assert.equal(chatPeople.avatarColour(7), chatPeople.avatarColour(7));
  assert.notEqual(chatPeople.avatarColour(1), chatPeople.avatarColour(2));
});

test('chat people: search finds every typed word anywhere, ignoring case and accents', () => {
  assert.ok(chatPeople.matches('vin pan', 'Vineet Pandey'));
  assert.ok(chatPeople.matches('PANDEY', 'Vineet Pandey'));
  assert.ok(chatPeople.matches('jose', 'José Ramos'));
  assert.ok(chatPeople.matches('', 'anyone'));
  assert.ok(!chatPeople.matches('vin dev', 'Vineet Pandey'));
});

test('chat people: list times are the time today, Yesterday, else the date (IST)', () => {
  const now = new Date('2026-12-14T09:30:00Z'); // 3:00 pm IST, Monday 14 Dec
  assert.match(chatPeople.whenShort('2026-12-14T04:00:00Z', now), /^09:30\s?am$/i);
  assert.equal(chatPeople.whenShort('2026-12-13T10:00:00Z', now), 'Yesterday');
  assert.equal(chatPeople.whenShort('2026-12-07T10:00:00Z', now), '7 Dec');
  // 13 Dec 19:00 UTC is already 14 Dec 00:30 in IST: today, so a time
  assert.match(chatPeople.whenShort('2026-12-13T19:00:00Z', now), /^12:30\s?am$/i);
});

test('chat typing: who is shown typing, and when it stops', () => {
  const map = { 4: { 1: 5000, 2: 900 }, 9: { 3: 800 } };
  assert.deepEqual(chatPeople.pruneTyping(map, 1000), { 4: { 1: 5000 } }); // times up: gone, empty chats too
  const still = { 4: { 1: 5000 } };
  assert.equal(chatPeople.pruneTyping(still, 1000), still); // nothing changed: the same object (no redraw)
  assert.equal(chatPeople.typingText([]), '');
  assert.equal(chatPeople.typingText(['Ravi Kumar']), 'Ravi is typing…');
  assert.equal(chatPeople.typingText(['Ravi Kumar', 'Asha']), 'Ravi and Asha are typing…');
  assert.equal(chatPeople.typingText(['A', 'B', 'C']), '3 people are typing…');
});

test('chat reactions: who reacted, in words', () => {
  const people = [{ id: 1, name: 'Ravi Kumar' }, { id: 2, name: 'Asha' }];
  assert.equal(chatPeople.reactedBy([9], 9, people), 'You');
  assert.equal(chatPeople.reactedBy([9, 1], 9, people), 'You and Ravi');
  assert.equal(chatPeople.reactedBy([1, 2, 7], 9, people), 'Ravi, Asha and someone'); // 7 left the chat
});

// ---------- chat: files in messages (features/chat/files.ts) and the emoji list (features/chat/emoji.ts) ----------
const chatFiles = await load('features/chat/files');
const chatEmoji = await load('features/chat/emoji');

test('chat files: pictures shown inside the chat, sizes and the list line', () => {
  assert.ok(chatFiles.isPicture({ content_type: 'image/gif' }));
  assert.ok(!chatFiles.isPicture({ content_type: 'image/heic' })); // most browsers can't show it
  assert.ok(!chatFiles.isPicture({ content_type: 'application/pdf' }));
  assert.equal(chatFiles.sizeText(532), '532 B');
  assert.equal(chatFiles.sizeText(14_500), '14 KB');
  assert.equal(chatFiles.sizeText(2_400_000), '2.3 MB');
  assert.equal(chatFiles.filesText(1, 'photo.png'), '📎 photo.png');
  assert.equal(chatFiles.filesText(3), '📎 3 files');
});

test('chat emoji: groups are filled, no repeats inside a group, no digits (the server refuses them)', () => {
  for (const g of chatEmoji.EMOJI_GROUPS) {
    assert.ok(g.emojis.length >= 20, g.key);
    assert.equal(new Set(g.emojis).size, g.emojis.length, g.key);
    for (const e of g.emojis) assert.ok(!/[\p{L}\p{N}\s]/u.test(e), `${g.key}: ${e}`);
  }
});

test('chat profile: phone numbers become tel: links, spaces and dashes dropped', () => {
  assert.equal(chatPeople.telHref('+91 98765-43210'), 'tel:+919876543210');
  assert.equal(chatPeople.telHref('022 2345 6789'), 'tel:02223456789');
  assert.equal(chatPeople.telHref('  '), null);
  assert.equal(chatPeople.telHref('+'), null);
  assert.equal(chatPeople.telHref('ask HR'), null);
});

// ---------- KJS Bot buttons call the same API as the Approvals page (features/chat/bot.ts) ----------
const { decisionCall } = await load('bot');

test('bot buttons: each request goes to its own decision API', () => {
  assert.equal(decisionCall({ type: 'leave', id: 4 }), '/attendance/leaves/approvals/4');
  assert.equal(decisionCall({ type: 'punch', id: 7 }), '/attendance/approvals/7');
  assert.equal(decisionCall({ type: 'file', id: 9 }), '/files/9/delete-decision');
});

// ---------- KJS Bot: the "Open" link only goes to a portal page (features/chat/botLink.ts) ----------
const { portalLink } = await load('botLink');

test('bot link: portal pages only, never another site or a script', () => {
  assert.ok(portalLink('/employee/attendance') && portalLink('/admin/approvals?punch=3'));
  for (const bad of ['', null, undefined, 'https://evil.example', '//evil.example/x', 'javascript:alert(1)', '/\\evil.example']) {
    assert.equal(portalLink(bad), false, String(bad));
  }
});

// ---------- Daily summaries show every line in the bell and pop-ups (notice-popups.ts bodyClass) ----------
test('summary bodies show all lines; other notifications stay at two lines', async () => {
  const { bodyClass } = await load('notice-popups');
  assert.equal(bodyClass({ kind: 'summary.morning' }), 'whitespace-pre-line');
  assert.equal(bodyClass({ kind: 'summary.evening' }), 'whitespace-pre-line');
  assert.equal(bodyClass({ kind: 'system.errors' }), 'whitespace-pre-line', 'an error alert lists several errors');
  assert.equal(bodyClass({ kind: 'leave.decided' }), 'line-clamp-2');
  assert.equal(bodyClass({ kind: 'summaryx' }), 'line-clamp-2');
});

// ---------- KJS Bot: approving a file delete asks first (features/chat/bot.ts confirmText) ----------
test('bot buttons: leave sends its step, and a rejection its reason', async () => {
  const { decisionBody, reasonQuestion } = await load('bot');
  const leave = { type: 'leave', id: 4, step: 'manager' };
  assert.deepEqual(decisionBody(leave, true), { approve: true, step: 'manager' });
  assert.deepEqual(decisionBody(leave, false, 'No cover'), { approve: false, step: 'manager', rejection_reason: 'No cover' });
  assert.deepEqual(decisionBody({ type: 'punch', id: 7 }, false), { approve: false });
  assert.ok(reasonQuestion(leave, false));
  assert.equal(reasonQuestion(leave, true), null);
  assert.equal(reasonQuestion({ type: 'file', id: 9 }, false), null);
});

test('bot buttons: only approving a file delete asks for confirmation', async () => {
  const { confirmText } = await load('bot');
  assert.equal(confirmText({ type: 'file', id: 9 }, true), 'Delete this file for good?');
  assert.equal(confirmText({ type: 'file', id: 9 }, false), null); // rejecting keeps the file
  assert.equal(confirmText({ type: 'leave', id: 4 }, true), null);
  assert.equal(confirmText({ type: 'punch', id: 7 }, true), null);
});

