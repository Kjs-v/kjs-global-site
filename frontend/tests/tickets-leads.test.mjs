// Tickets (words, the list's query, SLA, the panel) and leads (My day summary, the Leads page's filters).
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

// ---------- Leads list on My day: summary numbers (Phase 4b; the timer rings went with the lead timers) ----------
const { leadSummary } = await load('lead-summary');

test('leadSummary counts open, new and closed', () => {
  assert.deepEqual(leadSummary([{ status: 'new' }, { status: 'new' }, { status: 'contacted' }, { status: 'closed' }, { status: 'contacted' }]),
    { open: 4, fresh: 2, closed: 1 });
  assert.deepEqual(leadSummary([]), { open: 0, fresh: 0, closed: 0 });
});

// ---------- tickets: words, the list's query, sorting, SLA ----------
const tk = await load('features/tickets/tickets');

test('word: the super admin renamed it, or the word itself (blank or odd values ignored)', () => {
  assert.equal(tk.word({ terms: { 'New ticket': 'Raise request' } }, 'New ticket'), 'Raise request');
  assert.equal(tk.word({ terms: { 'New ticket': '   ' } }, 'New ticket'), 'New ticket');
  assert.equal(tk.word({ terms: { 'New ticket': 5 } }, 'New ticket'), 'New ticket');
  assert.equal(tk.word(null, 'Open'), 'Open');
  assert.equal(tk.word({ terms: {} }, 'constructor'), 'constructor'); // not the object's own property names
});

test('ticketQuery: lists repeat their key, empty values are left out, search is trimmed and encoded', () => {
  const q = new URLSearchParams(tk.ticketQuery({ ...tk.EMPTY_FILTER, q: '  a&b=c ', status: ['New', 'On hold'], assignee: [0, 7] }));
  assert.deepEqual(q.getAll('status'), ['New', 'On hold']);
  assert.deepEqual(q.getAll('assignee'), ['0', '7']);
  assert.equal(q.get('q'), 'a&b=c');
  assert.equal(q.get('severity'), null);
  assert.equal(q.get('date_from'), null);
  assert.equal(q.get('page'), '1');
});

test('nextSort: same column flips, another column sorts by it, and both go back to page 1', () => {
  const f = { ...tk.EMPTY_FILTER, page: 4 };
  assert.deepEqual([tk.nextSort(f, 'number').desc, tk.nextSort(f, 'number').page], [false, 1]);
  assert.deepEqual([tk.nextSort(f, 'title').sort, tk.nextSort(f, 'title').desc], ['title', true]);
});

test('list opens newest first by number, 20 a page; the Ticket column flips to oldest and back', () => {
  assert.deepEqual([tk.EMPTY_FILTER.sort, tk.EMPTY_FILTER.desc, tk.EMPTY_FILTER.size], ['number', true, 20]);
  const once = tk.nextSort(tk.EMPTY_FILTER, 'number');
  assert.equal(once.desc, false); // the first click already changes the order (it used to look like nothing happened)
  assert.equal(tk.nextSort(once, 'number').desc, true);
  const q = new URLSearchParams(tk.ticketQuery(tk.EMPTY_FILTER));
  assert.deepEqual([q.get('size'), q.get('sort'), q.get('desc')], ['20', 'number', 'true']);
});

test('nextSort: the SLA columns start soonest due first, then flip; other columns still start biggest first', () => {
  for (const col of ['response_due', 'resolution_due']) {
    const once = tk.nextSort({ ...tk.EMPTY_FILTER, page: 3 }, col);
    assert.deepEqual([once.sort, once.desc, once.page], [col, false, 1]);
    assert.equal(tk.nextSort(once, col).desc, true);
  }
  // From one SLA column to the other: still soonest first, not the old column's direction
  assert.equal(tk.nextSort({ ...tk.EMPTY_FILTER, sort: 'response_due', desc: true }, 'resolution_due').desc, false);
  assert.equal(tk.nextSort(tk.EMPTY_FILTER, 'severity').desc, true);
  assert.equal(tk.nextSort(tk.EMPTY_FILTER, 'Response_due').desc, true); // only the exact keys
});

test('ticketQuery: the Escalated button off sends no escalated at all (never "false"), on sends true', () => {
  assert.equal(new URLSearchParams(tk.ticketQuery(tk.EMPTY_FILTER)).has('escalated'), false);
  assert.equal(new URLSearchParams(tk.ticketQuery({ ...tk.EMPTY_FILTER, escalated: 'true' })).get('escalated'), 'true');
});

test('slaState: met, breached (open or done late), due, or none', () => {
  const due = '2026-12-11T10:00:00Z', at = Date.parse(due);
  assert.equal(tk.slaState(null, null), null);
  assert.equal(tk.slaState(due, null, at - 1), 'due');
  assert.equal(tk.slaState(due, null, at + 1), 'breached');
  assert.equal(tk.slaState(due, '2026-12-11T09:59:00Z'), 'met');
  assert.equal(tk.slaState(due, '2026-12-11T10:01:00Z'), 'breached');
});

test('countWords and isDone', () => {
  assert.equal(tk.countWords('  printer   is\njammed '), 3);
  assert.equal(tk.countWords(''), 0);
  const s = { statuses: [{ key: 'New' }, { key: 'Closed', done: true }] };
  assert.equal(tk.isDone(s, 'Closed'), true);
  assert.equal(tk.isDone(s, 'Gone'), false);
});

test('statusColor: the six usual statuses by name, renamed or new ones by what they do', () => {
  const s = { statuses: [
    { key: 'Open' }, { key: 'In progress' }, { key: 'On hold', pause: true }, { key: 'Waiting for reply', pause: true },
    { key: 'Resolved', done: true }, { key: 'Closed', done: true },
  ] };
  assert.deepEqual(s.statuses.map((x) => tk.statusColor(s, x.key)), ['blue', 'amber', 'rose', 'teal', 'green', 'dark']);
  assert.equal(tk.statusColor(s, ' on HOLD '), 'rose'); // case and spaces don't matter
  // The super admin renamed or added some: the first is blue, a paused one rose, a finished one green, the rest amber
  const r = { statuses: [{ key: 'Fresh' }, { key: 'Doing' }, { key: 'Parked', pause: true }, { key: 'Done', done: true }] };
  assert.deepEqual(r.statuses.map((x) => tk.statusColor(r, x.key)), ['blue', 'amber', 'rose', 'green']);
  // A status removed from the settings (still on an old ticket), or no settings yet: amber, never a crash
  assert.equal(tk.statusColor(r, 'Gone'), 'amber');
  assert.equal(tk.statusColor(null, 'Gone'), 'amber');
  assert.equal(tk.statusColor(null, 'Closed'), 'dark');
});

test('eventText: one assignee and the members (17 Dec), old "assignees" rows still read', () => {
  const names = { 3: 'Asha Rao', 7: 'Vikram Kale' };
  const ev = (kind, detail) => tk.eventText({ kind, detail, names });
  assert.equal(ev('assignee', { from: null, to: 3 }), 'assigned it to Asha Rao');
  assert.equal(ev('assignee', { from: 3, to: 7 }), 'reassigned it from Asha Rao to Vikram Kale');
  assert.equal(ev('assignee', { from: 3, to: null }), 'unassigned Asha Rao');
  assert.equal(ev('assignee', { from: 9, to: 3, system: true }), 'reassigned it from #9 to Asha Rao'); // a name gone
  assert.equal(ev('members', { added: [3], removed: [7] }), 'Members: added Asha Rao; removed Vikram Kale');
  assert.equal(ev('members', {}), 'Members: no change');
  assert.equal(ev('assignees', { added: [3], removed: [] }), 'Assignees: added Asha Rao');
  // Odd details never crash
  assert.equal(typeof tk.eventText({ kind: 'assignee', detail: null }), 'string');
  assert.equal(typeof tk.eventText({ kind: 'members', detail: { added: 'x' } }), 'string');
});

test('eventText: each Activity line in words, renamed words used, odd details never crash', () => {
  const w = (x) => ({ Status: 'Stage', Open: 'Live' })[x] ?? x;
  assert.equal(tk.eventText({ kind: 'status', detail: { from: 'New', to: 'Open' } }, w), 'changed Stage from New to Live');
  assert.equal(tk.eventText({ kind: 'sub_project', detail: { from: null, to: 'Network' } }), 'changed Sub project from — to Network');
  assert.equal(tk.eventText({ kind: 'p1_alert', detail: { system: true } }), 'sent the P1 alert');
  assert.equal(tk.eventText({ kind: 'escalated', detail: { from: false, to: true, system: true } }), 'escalated it (past its resolution time)');
  assert.equal(tk.eventText({ kind: 'escalated', detail: { from: false, to: true } }), 'changed Escalated from no to yes');
  assert.equal(tk.eventText({ kind: 'assignees', detail: { added: [2], removed: [3] }, names: { 2: 'Asha', 3: '' } }), 'Assignees: added Asha; removed #3');
  assert.equal(tk.eventText({ kind: 'assignees', detail: {} }), 'Assignees: no change');
  assert.equal(tk.eventText({ kind: 'created', detail: null }), 'raised the ticket');
  assert.equal(tk.eventText({ kind: 'title', detail: { from: 'a', to: 'b' } }), 'changed the title');
  assert.equal(tk.eventText({ kind: 'something_new', detail: {} }), 'something_new');
});

test('mentionAt: finds the @name being typed at the cursor, not emails or finished words', () => {
  assert.deepEqual(tk.mentionAt('hi @As', 6), { start: 3, query: 'As' });
  assert.deepEqual(tk.mentionAt('@', 1), { start: 0, query: '' });
  assert.equal(tk.mentionAt('mail me at a@b.com', 18), null); // an email address
  assert.equal(tk.mentionAt('hi @Asha done', 13), null); // cursor after a space
  assert.deepEqual(tk.mentionAt('hi @Asha done', 8), { start: 3, query: 'Asha' });
});

test('keptMentions: only people whose @Name is still in the text, each once', () => {
  const p = [{ id: 1, name: 'Asha Rao' }, { id: 2, name: 'Ravi' }, { id: 1, name: 'Asha Rao' }];
  assert.deepEqual(tk.keptMentions('thanks @Asha Rao and @Ravi', p), [1, 2]);
  assert.deepEqual(tk.keptMentions('thanks @Asha', p), []);
});

test('keptMentions: a longer name never keeps a shorter one, and odd characters in names are safe', () => {
  const asha = { id: 1, name: 'Asha' }, ashaRao = { id: 2, name: 'Asha Rao' }, odd = { id: 3, name: 'R. (QA)+' };
  assert.deepEqual(tk.keptMentions('ping @Asha Rao', [asha, ashaRao]), [2]);
  assert.deepEqual(tk.keptMentions('@Asha and @Asha Rao.', [asha, ashaRao]).sort(), [1, 2]);
  assert.deepEqual(tk.keptMentions('hi @Ashalata', [asha]), []);
  assert.deepEqual(tk.keptMentions('cc @R. (QA)+, thanks', [odd]), [3]);
});

test('ringPoints: evenly round the middle, the first on top; none for no links', () => {
  assert.deepEqual(tk.ringPoints(0, 100, 100, 50), []);
  assert.deepEqual(tk.ringPoints(1, 100, 100, 50), [{ x: 100, y: 50 }]);
  assert.deepEqual(tk.ringPoints(2, 100, 100, 50), [{ x: 100, y: 50 }, { x: 100, y: 150 }]);
  assert.equal(tk.ringPoints(7, 0, 0, 10).length, 7);
});

test('eventText: links and sub-tickets, with the prefix; odd details stay readable', () => {
  assert.equal(tk.eventText({ kind: 'link', detail: { number: 12, kind: 'blocks' } }, undefined, 'KJS-'), 'linked: blocks KJS-12');
  assert.equal(tk.eventText({ kind: 'unlink', detail: { number: 3, kind: 'blocked_by' } }, undefined, 'KJS-'), 'unlinked: blocked by KJS-3');
  assert.equal(tk.eventText({ kind: 'link', detail: { kind: 'weird' } }), 'linked: relates to a ticket');
  assert.equal(tk.eventText({ kind: 'sub_ticket', detail: { number: 9 } }, undefined, 'T-'), 'added sub-ticket T-9');
});

test('ticket settings helpers: move, sub projects from text, in-use lines', () => {
  assert.deepEqual(tk.moveItem([1, 2, 3], 1, -1), [2, 1, 3]);
  assert.deepEqual(tk.moveItem([1, 2, 3], 2, 1), [1, 2, 3]);
  assert.deepEqual(tk.moveItem([1, 2, 3], 0, -1), [1, 2, 3]);
  assert.deepEqual(tk.moveItem([1], 5, 1), [1]);
  assert.deepEqual(tk.subsFromText(' Leads, Chat ,, leads,  Big   room '), ['Leads', 'Chat', 'Big room']);
  assert.deepEqual(tk.subsFromText(''), []);
  assert.deepEqual(tk.inUseLines({ severities: ['Low'], sub_projects: ['IT / Net'], odd: 'x' }), ['Severities: Low', 'Sub projects: IT / Net']);
  assert.deepEqual(tk.inUseLines(null), []);
  assert.deepEqual(tk.inUseLines('x'), []);
});

// ---------- The one Leads page: the filters live in the address (features/leadsHub/api.ts) ----------
test('Leads filters: the address round-trips, bad values fall back to "no filter", no filter = a plain address', async () => {
  const hub = await load('features/leadsHub/api');
  assert.equal(hub.filtersQuery(hub.NO_FILTERS), '');
  const f = { ...hub.NO_FILTERS, source: 'koko', state: 'unassigned', result: '', order: 'old' };
  const q = hub.filtersQuery(f);
  assert.deepEqual(hub.filtersFrom(new URLSearchParams(q.slice(1))), f); // "no result yet" ('') survives the trip
  const bad = hub.filtersFrom(new URLSearchParams('source=fax&order=sideways&date_from=13/12/2026&q=' + 'x'.repeat(300)));
  assert.equal(bad.source, '');
  assert.equal(bad.order, 'new');
  assert.equal(bad.date_from, '');
  assert.equal(bad.q.length, 100);
  assert.equal(hub.moreInUse({ ...hub.NO_FILTERS, country: 'UAE', order: 'old', q: 'abc', source: 'koko' }), 2); // search and source are on screen
});

test('tickets list: two-letter circles', () => {
  assert.equal(tk.initials('Asha Rao'), 'AR');
  assert.equal(tk.initials('  vineet   kumar  singh '), 'VS'); // first and last word, any spaces
  assert.equal(tk.initials('Nishita'), 'NI');
  assert.equal(tk.initials('X'), 'X');
  assert.equal(tk.initials(''), '?');
  assert.equal(tk.initials('   '), '?');
  assert.equal(tk.initials('ಅನಿಲ್ ಕುಮಾರ್'), 'ಅಕ'); // other scripts: whole letters, not half of one
  assert.equal(tk.initials('😀 Smile'), '😀S'); // an emoji is one letter, not two broken halves
});

test('tickets list: time in short words', () => {
  const M = 60000, H = 60 * M;
  assert.equal(tk.spanText(0), '1m'); // never "0m"
  assert.equal(tk.spanText(29 * 1000), '1m');
  assert.equal(tk.spanText(40 * M), '40m');
  assert.equal(tk.spanText(60 * M), '1h');
  assert.equal(tk.spanText(3 * H + 40 * M), '3h 40m');
  assert.equal(tk.spanText(18 * H), '18h');
  assert.equal(tk.spanText(24 * H), '1 day');
  assert.equal(tk.spanText(47 * H), '1 day');
  assert.equal(tk.spanText(4 * 24 * H), '4 days');
  assert.equal(tk.spanText(-90 * M), '1h 30m'); // a negative length reads the same
});

test('tickets list: SLA cells (Due in, Met on time, Late by)', () => {
  const now = Date.parse('2026-12-13T10:00:00Z');
  const at = (h) => new Date(now + h * 3600000).toISOString();
  assert.deepEqual(tk.slaCell(at(3 + 40 / 60), null, now), { state: 'due', text: 'Due in 3h 40m' });
  assert.deepEqual(tk.slaCell(at(-18), null, now), { state: 'breached', text: 'Late by 18h' }); // still open, late
  assert.deepEqual(tk.slaCell(at(-2), at(-1), now), { state: 'breached', text: 'Late by 1h' }); // stopped late: by how much it was late
  assert.deepEqual(tk.slaCell(at(5), at(1), now), { state: 'met', text: 'Met on time' });
  assert.deepEqual(tk.slaCell(at(0), at(0), now), { state: 'met', text: 'Met on time' }); // on the minute is on time
  assert.equal(tk.slaCell(null, null, now), null); // no SLA for this severity
  assert.equal(tk.slaCell('not a date', null, now), null); // never "Due in NaNm"
  assert.equal(tk.slaCell(at(1), 'garbage', now), null);
});

test('tickets list: breaking cases for the helpers', () => {
  const now = Date.parse('2026-12-13T10:00:00Z');
  // Far past and far future: words, not exponent numbers
  assert.equal(tk.slaCell('1970-01-01T00:00:00Z', null, now).text, 'Late by 20800 days');
  assert.match(tk.slaCell('2099-01-01T00:00:00Z', null, now).text, /^Due in \d+ days$/);
  assert.equal(tk.spanText(Number.MAX_SAFE_INTEGER).includes('e+'), false);
  // A clock stopped before the ticket was due, by milliseconds: still on time
  assert.equal(tk.slaCell('2026-12-13T10:00:00.001Z', '2026-12-13T10:00:00.000Z', now).state, 'met');
  // Time zones in the text: the same moment, the same answer
  assert.deepEqual(tk.slaCell('2026-12-13T15:29:00+05:30', null, now), { state: 'breached', text: 'Late by 1m' });
  // An empty end is "still running", not "stopped at 1970"
  assert.equal(tk.slaCell('2026-12-14T10:00:00Z', '', now).text, 'Due in 1 day');
  // Names: very long, only symbols, tabs and new lines
  assert.equal(tk.initials('a'.repeat(10000)), 'AA');
  assert.equal(tk.initials('- -'), '--');
  assert.equal(tk.initials('\tAsha\nRao\r'), 'AR');
  // An old Activity line still reads right after New was removed
  assert.equal(tk.eventText({ kind: 'status', detail: { from: 'New', to: 'Open' } }), 'changed Status from New to Open');
  // A status list with no New: the query keeps whatever is asked (old links), the server answers empty
  assert.deepEqual(new URLSearchParams(tk.ticketQuery({ ...tk.EMPTY_FILTER, status: ['New'] })).getAll('status'), ['New']);
});

test('tickets panel: widths from the config, made safe', () => {
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: 70, ticket_panel_width_min: 40, ticket_panel_width_max: 95 }), { min: 40, max: 95, start: 70 });
  assert.deepEqual(tk.panelWidths(undefined), { min: 40, max: 95, start: 70 }); // an older server: the defaults
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: 10, ticket_panel_width_min: -5, ticket_panel_width_max: 500 }), { min: 30, max: 100, start: 30 });
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: 70, ticket_panel_width_min: 90, ticket_panel_width_max: 50 }), { min: 90, max: 90, start: 90 }); // out of order: never min > max
  assert.deepEqual(tk.panelWidths({ ticket_panel_width: NaN, ticket_panel_width_min: Infinity }), { min: 40, max: 95, start: 70 });
  const w = { min: 40, max: 95, start: 70 };
  assert.equal(tk.clampWidth(55.6, w), 56);
  assert.equal(tk.clampWidth(10, w), 40);
  assert.equal(tk.clampWidth(120, w), 95);
  assert.equal(tk.clampWidth('62', w), 62); // a width kept in the browser (text)
  for (const bad of [null, undefined, '', 'wide', NaN, {}, [], '  ']) assert.equal(tk.clampWidth(bad, w), 70);
  assert.equal(tk.widthAt(300, 1000), 70);
  assert.equal(tk.widthAt(0, 1000), 100);
  assert.equal(tk.widthAt(1200, 1000), -20); // past the right edge: clampWidth makes it the smallest
  assert.equal(tk.widthAt(10, 0), 100); // no screen width: never a division by zero
});

test('tickets: one SLA answer for the list and the panel', () => {
  const now = Date.parse('2026-12-13T10:00:00Z');
  const at = (h) => new Date(now + h * 3600000).toISOString();
  const base = { response_due: at(2), resolution_due: at(20), first_response_at: null, done_at: null };
  assert.deepEqual(tk.ticketSla(base, now).response, { state: 'due', text: 'Due in 2h', due: at(2) });
  // Closed by the raiser with no reply from anyone else: "No reply", never "Met on time"
  assert.deepEqual(tk.ticketSla({ ...base, done_at: at(-1) }, now).response, { state: 'none', text: 'No reply', due: at(2) });
  // Reopened (done_at gone) with still no reply: the clock runs again, not "Met"
  assert.equal(tk.ticketSla({ ...base, response_due: at(-5) }, now).response.text, 'Late by 5h');
  assert.equal(tk.ticketSla({ ...base, first_response_at: at(1) }, now).response.state, 'met');
  assert.equal(tk.ticketSla({ ...base, done_at: at(-1) }, now).resolution.state, 'met');
  // No SLA for this severity, or a broken date: no cell
  assert.deepEqual(tk.ticketSla({ ...base, response_due: null, resolution_due: null, done_at: at(0) }, now), { response: null, resolution: null });
  assert.equal(tk.ticketSla({ ...base, response_due: 'junk', done_at: at(0) }, now).response, null);
});

test('tickets: on hold the response shows as met, even if it was already late', () => {
  const now = Date.parse('2026-12-13T10:00:00Z');
  const at = (h) => new Date(now + h * 3600000).toISOString();
  const late = { response_due: at(-5), resolution_due: at(-1), first_response_at: at(-3), done_at: null };
  const held = tk.ticketSla({ ...late, on_hold: true }, now);
  assert.deepEqual(held.response, { state: 'met', text: 'Met on time', due: at(-5) });
  assert.equal(held.resolution.text, 'Late by 1h'); // a late resolution stays late
  assert.equal(tk.ticketSla({ ...late, first_response_at: null, on_hold: true }, now).response.state, 'met');
  assert.equal(tk.ticketSla({ ...late, first_response_at: at(-6), on_hold: true }, now).response.state, 'met'); // in time
  // The hold ended: its real result again
  assert.equal(tk.ticketSla({ ...late, on_hold: false }, now).response.text, 'Late by 2h');
  // No response time, or a broken date: still no cell
  assert.equal(tk.ticketSla({ ...late, response_due: null, on_hold: true }, now).response, null);
  assert.equal(tk.ticketSla({ ...late, response_due: 'junk', on_hold: true }, now).response, null);
});

test('newest: an older answer arriving late never replaces a newer badge count', () => {
  const o = { shown: 0 };
  assert.equal(tk.newest(o, 2), true); // "seen" (sent second) answers first
  assert.equal(tk.newest(o, 1), false); // the ticket load sent before it answers late: ignored
  assert.equal(tk.newest(o, 3), true); // a newer load counts again
  assert.equal(o.shown, 3);
});

test('a typed-in lead: only its nine fields count, and only when really filled', async () => {
  const { filledCount } = await load('features/leads/filled');
  assert.equal(filledCount({}), 0);
  assert.equal(filledCount({ name: 'Ravi', company: '   ', phone: '' }), 1); // spaces and an empty phone don't count
  assert.equal(filledCount({ email: 'a@test.com', message: 'Coffee' }), 2);
  assert.equal(filledCount({ name: 'Ravi', files: 'card.pdf', extra: 'x' }), 1); // not lead fields
});

// ---------- Lead finder (features/leadHarvest) ----------
const answers = () => load('features/leadHarvest/taskAnswers', "const countryByCode = (c) => ({ EG: { name: 'Egypt' }, GB: { name: 'United Kingdom' } })[c];");

test('lead finder: opening and saving a search task keeps its sources and buyers', async () => {
  const { EMPTY, WHO, buyersOf, sourcesOf, toForm } = await answers();
  const now = toForm({ ...EMPTY, id: 1, buyer_types: WHO.now.buyers, sources: ['web_search'] });
  assert.equal(now.who, 'now'); // saved with no feed: still "Buyers asking right now", not "Importers"
  assert.deepEqual([sourcesOf(now), buyersOf(now)], [['web_search'], WHO.now.buyers]);
  // Made on the lead platform's own form with a mix this form can't show: kept as it is
  const mixed = toForm({ ...EMPTY, id: 2, buyer_types: ['importer', 'hotel'], sources: ['wikidata'] });
  assert.deepEqual([sourcesOf(mixed), buyersOf(mixed)], [['wikidata'], ['importer', 'hotel']]);
  // Another "who" picked: that one's usual places and buyers
  const shops = { ...now, who: 'shops' };
  assert.deepEqual([sourcesOf(shops), buyersOf(shops)], [['osm', 'wikidata', 'web_search'], WHO.shops.buyers]);
  assert.equal(toForm(EMPTY).who, 'bulk');
  assert.deepEqual(sourcesOf(toForm(EMPTY)), ['osm', 'wikidata', 'web_search']);
});

test('lead finder: typing own product words never drops a picked product', async () => {
  const { EMPTY, pickProducts, toForm, typeOwn } = await answers();
  let f = pickProducts(toForm({ ...EMPTY, products: ['wafers'] }), ['wafers', 'coffee'], ['coffee']); // Coffee picked with its button
  for (const text of ['coffee', 'coffee j', 'coffee jelly']) f = typeOwn(f, [text]);
  assert.deepEqual(f.task.products, ['wafers', 'coffee', 'coffee jelly']);
  f = typeOwn(f, []);
  assert.deepEqual(f.task.products, ['wafers', 'coffee']);
  // A typed word switched off with its button is not brought back by typing on
  f = pickProducts(typeOwn(f, ['Halva', 'toffee']), ['wafers', 'coffee', 'toffee'], ['halva']);
  assert.deepEqual([f.own, typeOwn(f, ['toffee', 'nougat']).task.products], [['toffee'], ['wafers', 'coffee', 'toffee', 'nougat']]);
});

test('lead finder: renaming a task changes nothing else, also places switched off with their links saved', async () => {
  const { EMPTY, WHO, buyersOf, fairsOf, sourcesOf, toForm, unitsOf } = await answers();
  const saves = (f) => ({ sources: sourcesOf(f), buyer_types: buyersOf(f), fairs: fairsOf(f), units: unitsOf(f) });
  const base = { ...EMPTY, id: 1, feed_urls: ['https://a.example/rss'], directory_urls: ['https://b.example/list'], fairs: ['ism'] };
  for (const over of [
    { sources: ['osm'] }, { sources: ['web_search'], buyer_types: WHO.now.buyers }, { sources: ['trade_fairs'] },
    { sources: ['news_feeds'], feed_urls: [] }, { sources: ['wikidata', 'directory_pages'], buyer_types: ['retail_chain'] },
    { sources: ['osm'], units: ['unit1', 'unit2'] }, // units set by hand on the lead platform
  ]) {
    const t = { ...base, ...over };
    assert.deepEqual(saves({ ...toForm(t), name: 'New name' }), { sources: t.sources, buyer_types: t.buyer_types, fairs: t.fairs, units: t.units });
  }
  // What the person does change still counts
  const f = toForm({ ...base, sources: ['osm'] });
  assert.deepEqual(sourcesOf({ ...f, task: { ...f.task, feed_urls: ['https://new.example/rss'] } }), ['osm', 'news_feeds']);
  assert.deepEqual(sourcesOf({ ...f, fairs: true }), ['osm', 'trade_fairs']);
  assert.deepEqual(sourcesOf({ ...f, who: 'now' }), ['web_search', 'news_feeds']);
  const on = toForm({ ...base, sources: ['osm', 'news_feeds', 'trade_fairs'] });
  assert.deepEqual(sourcesOf({ ...on, fairs: false, task: { ...on.task, feed_urls: [] } }), ['osm']);
  assert.deepEqual(unitsOf({ ...f, task: { ...f.task, products: ['coffee'] } }), ['unit1']);
  // A new task: links and fairs added on the form are used
  const fresh = toForm(EMPTY);
  assert.deepEqual(sourcesOf({ ...fresh, fairs: true, task: { ...fresh.task, directory_urls: ['https://c.example'] } }),
    ['osm', 'wikidata', 'web_search', 'directory_pages', 'trade_fairs']);
});

test('lead finder: a product typed first and then picked with "Pick all" stays when the box is changed', async () => {
  const { EMPTY, pickProducts, toForm, typeOwn } = await answers();
  const drinks = ['coffee', 'instant coffee'];
  let f = typeOwn(toForm({ ...EMPTY, products: ['wafers'] }), ['coffee', 'halva']);
  f = pickProducts(f, [...f.task.products, 'instant coffee'], drinks);
  assert.deepEqual(f.own, ['halva']);
  assert.deepEqual(typeOwn(f, []).task.products, ['wafers', ...drinks]);
});

test('lead finder: country names, short ones ours, the rest from the shared list', async () => {
  const { countryName } = await answers();
  assert.deepEqual(['AE', 'GB', 'EG', 'XX'].map(countryName), ['UAE', 'UK', 'Egypt', 'XX']);
});

test('lead finder: a half-typed follow-up date is never saved', async () => {
  const { pickedFollowUp } = await load('features/leadHarvest/followUp');
  for (const v of ['', 'x', '0002-01-05T10:00', '0202-01-05T10:00']) assert.equal(pickedFollowUp(v), null);
  assert.equal(pickedFollowUp('2027-01-05T10:00'), new Date('2027-01-05T10:00').toISOString());
});
