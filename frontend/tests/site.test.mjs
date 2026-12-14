// The public website's helpers: partner types, R2 pictures, the catalogue (offer badge, images, items),
// the insights tracker and copy to clipboard.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { srcFile, ORIGIN, load } from './_load.mjs';

// insights.ts uses window (location, listeners): a bare one, as the browser would have

globalThis.window = { location: { origin: ORIGIN } };

// ---------- partner types: "broker" is shown as "Referral partner" (UI step 4) ----------
const { PARTNER_TYPES, partnerLabel } = await load('partners');

test('partnerLabel shows "Referral partner" for the saved value "broker"', () => {
  assert.equal(partnerLabel('broker'), 'Referral partner');
  assert.equal(partnerLabel('forwarder'), 'Freight forwarder');
});

test('partnerLabel shows an unknown saved value as it is (never blank)', () => {
  assert.equal(partnerLabel('reseller'), 'reseller');
});

test('partner labels are the same here and in the backend (content_service.PARTNER_LABELS)', () => {
  const py = readFileSync(fileURLToPath(new URL('../../backend/app/services/content_service.py', import.meta.url)), 'utf8');
  const dict = py.match(/PARTNER_LABELS = \{([\s\S]*?)\}/)?.[1] ?? '';
  const backend = Object.fromEntries([...dict.matchAll(/"(\w+)": "([^"]+)"/g)].map((m) => [m[1], m[2]]));
  assert.deepEqual(backend, Object.fromEntries(PARTNER_TYPES));
});

test('partner types keep the values the API accepts, and no label says "Broker"', () => {
  assert.deepEqual(PARTNER_TYPES.map(([value]) => value), ['agent', 'broker', 'forwarder', 'distributor', 'other']);
  assert.ok(PARTNER_TYPES.every(([, label]) => !/broker/i.test(label)));
});

// ---------- site pictures on Cloudflare R2 (shared/lib/assets.ts) ----------
const { asset } = await load('assets');
const R2 = 'https://pub-test.r2.dev';

test('asset: pictures and flags move to R2 when an address is set', () => {
  assert.equal(asset('/images/products/wafer-time.jpg', R2), `${R2}/images/products/wafer-time.jpg`);
  assert.equal(asset('/flags/in.svg', R2), `${R2}/flags/in.svg`);
});

test('asset: unchanged without an address, and for anything that is not a site picture', () => {
  assert.equal(asset('/images/kjs/logo/Kjs.png', ''), '/images/kjs/logo/Kjs.png');
  assert.equal(asset('/images/kjs/logo/Kjs.png'), '/images/kjs/logo/Kjs.png'); // NEXT_PUBLIC_ASSET_BASE not set in tests
  for (const p of ['/api/v1/public/files/12', '/imagesX/a.jpg', '/products/coffee', '']) assert.equal(asset(p, R2), p, p);
});

// ---------- offer badge (UI step 6): "Up to X% OFF", only when staff set an offer ----------
const assetsSource = readFileSync(srcFile('assets.ts'), 'utf8').replace(/export /g, '');
const catalogueLib = await load('catalogue', '', assetsSource);
const { offerLabel, imageOf, isUploaded, rangeText } = catalogueLib;

// `parent`: the category it sits inside, as the API sends it (config/catalogue.ini [catalogue.groups])
const GROUP = { 'chocolate-bars': 'confectionery', wafers: 'confectionery', biscuits: 'confectionery', 'marshmallow-cakes': 'confectionery' };
const cat = (slug, name = slug, parent = GROUP[slug] ?? null) => ({ id: 1, slug, name, description: '', product_count: 1, parent });

test('rangeText: the visible top-level categories in words, or the full range without a list', () => {
  assert.equal(rangeText([cat('coffee', 'Coffee')]), 'coffee');
  assert.equal(rangeText([cat('coffee', 'Coffee'), cat('health-drinks', 'Health drinks'), cat('wafers', 'Wafers')]), 'coffee and health drinks');
  assert.equal(rangeText([cat('coffee', 'Coffee'), cat('tea', 'Tea'), cat('confectionery', 'Confectionery')]), 'coffee, tea and confectionery');
  assert.equal(rangeText(null), 'coffee, health drinks and confectionery');
});

test('a new group needs no code: the top level follows the parent each category gets from the API', () => {
  // tea = green-tea, black-tea in config/catalogue.ini: the API sends parent: 'tea' on both
  assert.equal(rangeText([cat('tea', 'Tea'), cat('green-tea', 'Green tea', 'tea'), cat('black-tea', 'Black tea', 'tea')]), 'tea');
  // wafers moved out of its group in catalogue.ini (parent null): a top-level category again
  assert.equal(rangeText([cat('coffee', 'Coffee'), cat('wafers', 'Wafers', null)]), 'coffee and wafers');
});

test('imageOf: own site paths only (served from public/ when no R2 address is set)', () => {
  assert.equal(imageOf({ image_path: '/images/products/x.jpg' }), '/images/products/x.jpg');
  for (const bad of ['', 'https://evil.example/x.jpg', '//evil.example/x.jpg']) assert.equal(imageOf({ image_path: bad }), null, bad);
});

test('imageOf: the image path first, else the uploaded photo, never an outside address', () => {
  const photo = '/api/v1/public/files/7';
  assert.equal(imageOf({ image_path: '/images/products/x.jpg', photo_url: photo }), '/images/products/x.jpg');
  assert.equal(imageOf({ image_path: '', photo_url: photo }), photo);
  assert.equal(imageOf({ image_path: '', photo_url: null }), null);
  assert.equal(imageOf({ image_path: '', photo_url: 'https://evil.example/x.jpg' }), null);
  assert.equal(isUploaded(photo), true);
  assert.equal(isUploaded('/images/products/x.jpg'), false);
});

test('offerLabel: "Up to X% OFF" for a set offer, nothing otherwise', () => {
  assert.equal(offerLabel(20), 'Up to 20% OFF');
  for (const none of [null, undefined, 0]) assert.equal(offerLabel(none), null, String(none));
});

// ---------- Website insights tracker (shared/lib/insights.ts) ----------
const insights = await load('insights');

test('insights: enquiry forms count as their button; other sources do not', () => {
  assert.equal(insights.buttonForSource('price_sheet'), 'price_sheet');
  assert.equal(insights.buttonForSource('spec_pdf'), 'spec_sheet');
  assert.equal(insights.buttonForSource('sample'), 'sample_quote');
  assert.equal(insights.buttonForSource('quote'), 'sample_quote');
  assert.equal(insights.buttonForSource('enquiry_form'), null);
  assert.equal(insights.buttonForSource(undefined), null);
});

test('insights: phone and WhatsApp links count without a tag; other links do not', () => {
  assert.equal(insights.linkButton('tel:+919703735666'), 'call');
  assert.equal(insights.linkButton('https://wa.me/919703735666?text=hi'), 'whatsapp');
  assert.equal(insights.linkButton('https://evil.example/wa.me/1'), null);
  assert.equal(insights.linkButton('/products/x'), null);
  assert.equal(insights.linkButton(null), null);
});

test('insights: only another site counts as a source, and only its address is sent', () => {
  assert.equal(insights.outsideReferrer('https://www.google.com/search?q=my+name', 'kjsindia.com'), 'https://www.google.com');
  assert.equal(insights.outsideReferrer('https://kjsindia.com/products', 'kjsindia.com'), undefined);
  assert.equal(insights.outsideReferrer('', 'kjsindia.com'), undefined);
  assert.equal(insights.outsideReferrer('not a link', 'kjsindia.com'), undefined);
});

test('insights: a search is recorded once, when long enough, at most 100 characters', () => {
  assert.equal(insights.searchToRecord('  Instant   Coffee ', '', 2), 'instant coffee');
  assert.equal(insights.searchToRecord('instant coffee', 'instant coffee', 2), null); // same as last time
  assert.equal(insights.searchToRecord('a', '', 2), null);
  assert.equal(insights.searchToRecord('x'.repeat(70000), '', 2).length, 100);
});

test('insights: batches keep the size limits; one huge event never blocks the others', () => {
  const page = (n) => ({ kind: 'page', path: `/p${n}` });
  assert.deepEqual(insights.batches([1, 2, 3].map(page), 2).map((b) => b.length), [2, 1]);
  const huge = { kind: 'page', path: '/' + 'x'.repeat(60000) };
  const out = insights.batches([page(1), huge, page(2)], 20, 48000);
  assert.deepEqual(out, [[page(1), page(2)]]);
});

function fakeBrowser() {
  const sent = [];
  const listeners = {};
  globalThis.fetch = async (url, init) => { sent.push({ url, body: JSON.parse(init.body), keepalive: init.keepalive }); return new Response(null, { status: 204 }); };
  globalThis.document = { visibilityState: 'visible', addEventListener: (k, fn) => { listeners[k] = fn; }, removeEventListener: () => {} };
  globalThis.window.addEventListener = () => {};
  globalThis.window.removeEventListener = () => {};
  globalThis.window.location.pathname = '/';
  globalThis.sessionStorage = { getItem: () => null, setItem: () => {} };
  return { sent, listeners };
}
const CONF = { on: true, send_every_seconds: 60, max_events_per_send: 2, search_pause_ms: 10, min_search_chars: 2, buttons: ['call'] };
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

test('insights: events wait until sent, at most max_events_per_send per request', () => {
  const { sent, listeners } = fakeBrowser();
  insights.track({ kind: 'page', path: '/' }); // not started yet: ignored
  const stop = insights.startInsights(CONF);
  try {
    insights.track({ kind: 'page', path: '/' });
    insights.track({ kind: 'click', path: '/', button: 'made_up' }); // not a counted button: ignored
    assert.equal(sent.length, 0); // waits for the timer or the tab hiding
    insights.track({ kind: 'click', path: '/', button: 'call' }); // the queue is full (2): sent now
    assert.equal(sent.length, 1);
    assert.equal(sent[0].url, '/api/v1/public/insights/events');
    assert.deepEqual(sent[0].body.events.map((e) => e.kind), ['page', 'click']);
    assert.match(sent[0].body.visit_id, /^[A-Za-z0-9-]{8,40}$/);
    assert.equal(sent[0].keepalive, false); // a normal request while the visitor is on the page
    insights.track({ kind: 'page', path: '/contact' });
    document.visibilityState = 'hidden';
    listeners.visibilitychange(); // tab hidden: sent at once, able to finish after the page closes
    assert.equal(sent.length, 2);
    assert.equal(sent[1].keepalive, true);
  } finally {
    stop();
  }
});

test('insights: switched off, nothing is collected or sent', () => {
  const { sent } = fakeBrowser();
  const stop = insights.startInsights({ ...CONF, on: false });
  try {
    insights.track({ kind: 'page', path: '/' });
    insights.track({ kind: 'page', path: '/' });
    insights.flush(true);
    assert.equal(sent.length, 0);
  } finally {
    stop();
  }
});

test('insights: a search keeps the page it was typed on; a cleared or abandoned search is not sent', async () => {
  const { sent } = fakeBrowser();
  const stop = insights.startInsights({ ...CONF, max_events_per_send: 1 });
  try {
    insights.trackSearch('wafers', 4);
    window.location.pathname = '/products/wafer'; // a result opened before the pause ended
    await wait(30);
    assert.deepEqual(sent.map((x) => x.body.events[0]), [{ kind: 'search', path: '/', query: 'wafers', results: 4 }]);
    insights.trackSearch('instant cof', 0);
    insights.cancelSearch(); // the box was cleared
    await wait(30);
    assert.equal(sent.length, 1);
    insights.trackSearch('matcha', 0);
  } finally {
    stop(); // stopping forgets the waiting search too
  }
  await wait(30);
  assert.equal(sent.length, 1);
});

// ---------- Product items (R19) ----------
test('items: the Admin box reads and writes one item per line, and names a wrong line instead of dropping it', () => {
  const { itemsFromLines, itemsToLines, itemsOf } = catalogueLib;
  const items = [{ no: '801', variant: 'Hazelnut', weight: '25 g', pieces: 24, per_case: 6 }, { no: '802', variant: '', weight: '40 g', pieces: 12, per_case: 8 }];
  const text = itemsToLines(items);
  assert.equal(text, '801 | Hazelnut | 25 g | 24 | 6\n802 |  | 40 g | 12 | 8');
  assert.deepEqual(itemsFromLines(text + '\n\n'), { items });
  assert.match(itemsFromLines('801 | Hazelnut | 25 g | 24\n').error, /line 1/);
  assert.match(itemsFromLines('ok | | 1 g | 1 | 1\n80 1 | | 25 g | 24 | 6').error, /line 2/);
  assert.match(itemsFromLines('801 | | 25 g | 0 | 6').error, /line 1/);
  // its own list first; an older answer's description lines still work
  assert.equal(itemsOf({ description: '', items })[0].perCase, '6');
  assert.equal(itemsOf({ description: '• Item 9: 5 g, 2 pieces per box, 3 per case' })[0].no, '9');
});

test('items: an emptied list stays empty, and the same number twice is named', () => {
  const { itemsFromLines, itemsOf } = catalogueLib;
  assert.deepEqual(itemsOf({ description: '• Item 9: 5 g, 2 pieces per box, 3 per case', items: [] }), []);
  assert.match(itemsFromLines('801 | | 25 g | 24 | 6\n801 | x | 30 g | 24 | 6').error, /line 2: item 801/);
});

// ---------- copy to clipboard (shared/lib/copy.ts; the contact footer's copy buttons) ----------
// A fake browser: the clipboard can work, refuse, or be missing; the old way (execCommand) can work or fail
const { copyText } = await load('copy');
// The real globals, put back after these tests (so later tests never see the fakes)
const realNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
const realDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
after(() => {
  if (realNavigator) Object.defineProperty(globalThis, 'navigator', realNavigator); else delete globalThis.navigator;
  if (realDocument) Object.defineProperty(globalThis, 'document', realDocument); else delete globalThis.document;
});
function fakeCopyBrowser({ clipboard = 'ok', exec = true } = {}) {
  const log = { clipboard: [], exec: 0, appended: 0, removed: 0, focused: [] };
  const button = { focus: () => log.focused.push('button') };
  const area = { value: '', style: {}, setAttribute() {}, select() {}, remove: () => { log.removed++; } };
  const nav = clipboard === 'missing' ? {} : {
    clipboard: {
      writeText: clipboard === 'throw-now'
        ? () => { throw new Error('throws at once'); }
        : async (t) => { if (clipboard === 'refuse') throw new Error('NotAllowedError'); log.clipboard.push(t); },
    },
  };
  Object.defineProperty(globalThis, 'navigator', { value: nav, configurable: true, writable: true });
  globalThis.document = {
    activeElement: button,
    createElement: () => area,
    body: { appendChild: () => { log.appended++; } },
    execCommand: () => { log.exec++; if (exec === 'throw') throw new Error('nope'); return exec; },
  };
  return { log, area };
}

test('copyText: the clipboard works', async () => {
  const { log } = fakeCopyBrowser();
  assert.equal(await copyText('+91 97037 35666'), true);
  assert.deepEqual(log.clipboard, ['+91 97037 35666']);
  assert.equal(log.exec, 0, 'the old way is not needed');
});

test('copyText: clipboard refused (not https) or missing (old browser): the old way, and focus comes back', async () => {
  for (const clipboard of ['refuse', 'missing']) {
    const { log, area } = fakeCopyBrowser({ clipboard });
    assert.equal(await copyText('13th Floor, Gowra Fountainhead'), true, clipboard);
    assert.equal(area.value, '13th Floor, Gowra Fountainhead');
    assert.equal(log.exec, 1);
    assert.equal(log.removed, 1, 'the hidden copy is removed');
    assert.deepEqual(log.focused, ['button'], 'a keyboard user stays on the button');
  }
});

test('copyText: everything refused or broken: false (the button then shows the text to copy by hand), never throws', async () => {
  for (const exec of [false, 'throw']) {
    const { log } = fakeCopyBrowser({ clipboard: 'refuse', exec });
    assert.equal(await copyText('contact@kjsindia.com'), false, String(exec));
    assert.equal(log.removed, 1, 'the hidden copy is removed even when copying fails');
    assert.deepEqual(log.focused, ['button']);
  }
  // No document at all (server render): false, no crash
  Object.defineProperty(globalThis, 'navigator', { value: {}, configurable: true, writable: true });
  delete globalThis.document;
  assert.equal(await copyText('x'), false);
});

test('copyText: without a clipboard API the old way runs during the click (before any wait)', async () => {
  const { log } = fakeCopyBrowser({ clipboard: 'missing' });
  const pending = copyText('+91 97037 35666');
  assert.equal(log.exec, 1, 'execCommand already ran: browsers refuse it once the click is over');
  assert.equal(await pending, true);
});

test('copyText: a clipboard API that throws at once (instead of refusing later) still falls back', async () => {
  const { log } = fakeCopyBrowser({ clipboard: 'throw-now' });
  assert.equal(await copyText('x'), true);
  assert.equal(log.exec, 1);
});
