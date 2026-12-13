// The new website look: the website builder, product list boxes, the WhatsApp button, the home page,
// product pages, the pack picker and the private label demo.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { load } from './_load.mjs';

// ---------- Website builder: the page editor's rules and the website's section order ----------
const { moveSection, toggleSection, saveProblem, sameRows, sectionLabel } = await load('sections');
const { orderBlocks } = await load('order');
const rows = (...pairs) => pairs.map(([section, is_active]) => ({ section, is_active }));

test('moveSection: up and down, never past either end, a new list each time', () => {
  const r = rows(['a', true], ['b', true], ['c', false]);
  assert.deepEqual(moveSection(r, 2, -1).map((x) => x.section), ['a', 'c', 'b']);
  assert.deepEqual(moveSection(r, 0, 1).map((x) => x.section), ['b', 'a', 'c']);
  for (const [i, d] of [[0, -1], [2, 1], [5, -1], [-1, 1], [1, 0], [1, 9]]) assert.equal(moveSection(r, i, d), r, `${i} ${d}`);
  assert.deepEqual(r.map((x) => x.section), ['a', 'b', 'c'], 'the original list is never changed');
});

test('toggleSection and saveProblem: a page can never be saved empty', () => {
  const r = rows(['a', true], ['b', false]);
  assert.equal(toggleSection(r, 1)[1].is_active, true);
  assert.equal(toggleSection(r, 7), r);
  assert.equal(saveProblem(r), null);
  assert.match(saveProblem(toggleSection(r, 0)), /at least one/);
  assert.match(saveProblem([]), /no sections/);
  assert.match(saveProblem(rows(['a', true], ['a', false])), /twice/);
  assert.equal(sameRows(r, rows(['a', true], ['b', false])), true);
  assert.equal(sameRows(r, rows(['b', false], ['a', true])), false);
  assert.equal(sectionLabel('a_new_one'), 'a_new_one', 'a section added in code later shows its code name');
});

test('orderBlocks: the saved order, only sections the page has, each once, never a blank page', () => {
  const blocks = { hero: 1, stats: 1, offer: 1 };
  assert.deepEqual(orderBlocks(['stats', 'hero'], blocks), ['stats', 'hero'], 'offer switched off');
  assert.deepEqual(orderBlocks(['stats', 'gone', 'stats', 42, 'hero'], blocks), ['stats', 'hero'], 'unknown, repeated, junk');
  for (const bad of [undefined, null, 'x', {}]) assert.deepEqual(orderBlocks(bad, blocks), ['hero', 'stats', 'offer'], String(bad));
  assert.deepEqual(orderBlocks([], blocks), ['hero', 'stats', 'offer'], 'an empty list (the server never sends one): the defaults');
  // The admin kept only a section this page has no block for yet: what they switched off stays off (the page then
  // shows its fallback), never the whole page in the default order
  assert.deepEqual(orderBlocks(['gone'], blocks), [], 'switched-off sections never come back');
});

// ---------- D3: product list boxes (blends, bulk sizes, pack kinds) ----------
test('wordsFromText / wordsToText: split by commas, trimmed, empties dropped; junk shows as empty', async () => {
  const { wordsFromText, wordsToText } = await load('catalogue');
  assert.deepEqual(wordsFromText(' Classic , Strong,,  ,Gold '), ['Classic', 'Strong', 'Gold']);
  assert.deepEqual(wordsFromText(''), []);
  assert.deepEqual(wordsFromText(' , ,'), []);
  assert.deepEqual(wordsFromText('Gold, gold'), ['Gold', 'gold'], 'repeats are kept: the server refuses them with a message');
  assert.equal(wordsToText(['25 kg bag', 'Tote']), '25 kg bag, Tote');
  for (const bad of [undefined, null, 'x', {}]) assert.equal(wordsToText(bad), '');
  assert.deepEqual(wordsFromText(wordsToText(['A', 'B c'])), ['A', 'B c'], 'round trip');
});

test('fieldProblems: the server refusal per box, entry numbers from 1, junk ignored', async () => {
  const { fieldProblems } = await load('catalogue');
  const L = { blends: 'Blends', pack_kinds: 'Pack kinds' };
  assert.equal(fieldProblems({ 'blends.1': 'Value error, may not contain ","' }, L), 'Blends, entry 2: may not contain ","');
  assert.equal(fieldProblems({ blends: 'Value error, each entry may appear only once', pack_kinds: 'Value error, at most 20 entries' }, L),
    'Blends: each entry may appear only once. Pack kinds: at most 20 entries');
  assert.equal(fieldProblems({ unknown_field: 'bad' }, L), 'unknown_field: bad', 'a field without a label keeps its name');
  for (const junk of [undefined, null, {}, [], 'x', { blends: 42 }, { blends: '' }]) assert.equal(fieldProblems(junk, L), null, JSON.stringify(junk));
});

// ---------- D4: the new look's floating WhatsApp button ----------
test('showWhatsApp: after the set scroll; 0 or a bad setting = always; a bad scroll value never shows it early', async () => {
  const { showWhatsApp } = await load('../shells/site/floating');
  assert.equal(showWhatsApp(0, 300), false);
  assert.equal(showWhatsApp(299, 300), false);
  assert.equal(showWhatsApp(300, 300), true);
  for (const bad of [0, -5, NaN, Infinity, '300', null, undefined]) assert.equal(showWhatsApp(0, bad), true, String(bad));
  assert.equal(showWhatsApp(NaN, 300), false);
  assert.equal(showWhatsApp(Infinity, 300), false, 'not a real position');
  // A page too short to ever scroll that far shows it at once (else it would never show there)
  assert.equal(showWhatsApp(0, 300, 120), true, 'can scroll only 120 px');
  assert.equal(showWhatsApp(0, 300, 0), true, 'no scrolling at all');
  assert.equal(showWhatsApp(0, 300, 300), false, 'can reach exactly 300: waits for it');
  assert.equal(showWhatsApp(0, 300, 5000), false);
  for (const odd of [NaN, -1, undefined]) assert.equal(showWhatsApp(0, 300, odd), false, `unknown height ${odd}: waits`);
  // The bottom of the page counts as reached: a scrollbar or zoom can leave the real end a little short of afterPx
  assert.equal(showWhatsApp(299, 300, 300), true, 'stopped 1 px short of the page bottom: counts as reached');
  assert.equal(showWhatsApp(298, 300, 300), false, '2 px short: not yet');
  assert.equal(showWhatsApp(290, 300, 305), false, 'not yet at the bottom, not yet at 300');
});

// ---------- D5: the new home page's rules ----------
test('heroLogos / cleanStats / loopSeconds: junk skipped, never an empty hero, odd settings in range', async () => {
  const { heroLogos, cleanStats, loopSeconds } = await load('showcase');
  const built = ['Nestlé', 'Unilever'];
  assert.deepEqual(heroLogos([], built), [{ name: 'Nestlé', logo: null }, { name: 'Unilever', logo: null }]);
  for (const junk of [null, undefined, 'x', {}]) assert.equal(heroLogos(junk, built).length, 2, String(junk));
  assert.deepEqual(heroLogos([{ name: ' Mayora ', logo: '/f/1.png' }, { name: 'mayora', logo: null }, { name: '', logo: '/x' }, { name: 'Dr', logo: 7 }, null], built),
    [{ name: 'Mayora', logo: '/f/1.png' }, { name: 'Dr', logo: null }], 'trimmed, repeats and nameless rows skipped, a bad logo is no logo');
  assert.deepEqual(heroLogos([{ name: '  ', logo: null }], built).map((l) => l.name), built, 'only junk rows: the built-in names');
  assert.deepEqual(cleanStats([{ number: '400+', label: 'tons per day' }, { number: '', label: 'x' }, { number: '9', label: ' ' }, null, { number: 5, label: 'n' }]),
    [{ number: '400+', label: 'tons per day' }]);
  for (const junk of [null, undefined, 'x', {}]) assert.deepEqual(cleanStats(junk), []);
  assert.equal(loopSeconds(30), 30);
  assert.equal(loopSeconds(1), 1, 'the range is checked by the backend (site_ui.ini), not repeated here');
  assert.equal(loopSeconds(300), 300);
  for (const bad of [0, -5]) assert.equal(loopSeconds(bad), 30, String(bad));
  for (const odd of [NaN, Infinity, '30', null, undefined]) assert.equal(loopSeconds(odd), 30, String(odd));
});

test('ringPlace: the front pack is biggest, lowest and on top; far ones hidden; a whole round lands in the same place', async () => {
  const { ringPlace, RING_FAR, RING_SLOTS } = await load('showcase');
  const front = ringPlace(0, 0, 10);
  assert.equal(front.scale, 1.35);
  assert.equal(front.opacity, 1);
  assert.ok(Math.abs(front.x) < 1e-9 && front.y === 1 && front.z === 200 && !front.hidden);
  for (let i = 1; i < 10; i++) assert.ok(ringPlace(i, 0, 10).z <= front.z && ringPlace(i, 0, 10).scale < front.scale, String(i));
  assert.equal(ringPlace(5, 0, 10).hidden, true, 'the pack at the back is hidden');
  assert.ok(5 > RING_FAR);
  assert.deepEqual(ringPlace(1, 0, 10).scale, ringPlace(9, 0, 10).scale, 'one place left or right looks the same');
  const a = ringPlace(3, 0.25, 10), b = ringPlace(3, 10.25, 10);
  for (const k of ['scale', 'opacity', 'hidden', 'z']) assert.equal(a[k], b[k], k);
  assert.ok(Math.abs(a.x - b.x) < 1e-9 && Math.abs(a.y - b.y) < 1e-9);
  for (let i = 0; i < 10; i++) { const o = ringPlace(i, -2.5, 10).opacity; assert.ok(o >= 0 && o <= 1, String(o)); }
  // 30 packs: the same spacing as 10 (they wait their turn), and no more than 7 on show
  for (const k of [1, 2, 3]) assert.ok(Math.abs(ringPlace(k, 0, 30).x - ringPlace(k, 0, RING_SLOTS).x) < 1e-9, `place ${k}`);
  assert.ok(Array.from({ length: 30 }, (_, i) => ringPlace(i, 0, 30)).filter((p) => !p.hidden).length <= 7);
});

test('ringStyle: container units the server can write; hidden packs are hidden', async () => {
  const { ringPlace, ringStyle } = await load('showcase');
  const s = ringStyle(ringPlace(0, 0, 10));
  assert.equal(s.transform, 'translate3d(0.000cqw, 16.000cqh, 0) scale(1.3500)');
  assert.equal(s.visibility, 'visible');
  assert.equal(ringStyle(ringPlace(5, 0, 10)).visibility, 'hidden');
  assert.equal(ringStyle(ringPlace(0, 0, 10)).zIndex, '200');
});

test('packsOf: the packs of one category only; general packs and junk never', async () => {
  const { packsOf } = await load('order');
  const packs = [{ name: 'A', category: 'coffee' }, { name: 'B', category: null }, { name: 'C', category: 'tea' }, null, { name: 'D' }, { name: 'E', category: 'coffee' }];
  assert.deepEqual(packsOf(packs, 'coffee').map((p) => p.name), ['A', 'E']);
  assert.deepEqual(packsOf(packs, 'biscuits'), []);
  for (const junk of [null, undefined, 'x', {}]) assert.deepEqual(packsOf(junk, 'coffee'), []);
});

test('cardPlace: the front card is nearest, on top and brightest; a full turn lands in the same place', async () => {
  const { cardPlace } = await load('catalogue');
  const front = cardPlace(0, 0, 6), back = cardPlace(3, 0, 6);
  assert.equal(front.zIndex, '200');
  assert.equal(back.zIndex, '0');
  assert.match(front.transform, /translate3d\(calc\(0\.0000 \* min\(36cqw, 430px\)\), 12\.00px, 106\.00px\)/);
  assert.match(back.transform, /-50\.00px, -106\.00px/, 'the back card sits higher and further away');
  assert.equal(front.filter, 'brightness(1.000)');
  assert.equal(back.filter, 'brightness(0.800)');
  assert.match(cardPlace(0, 0, 2).transform, /min\(27cqw, 430px\)/, 'two cards stand closer together');
  assert.deepEqual(cardPlace(2, 0.3, 6), cardPlace(2, 0.3 + Math.PI * 2, 6));
  assert.equal(cardPlace(0, 0, 0).zIndex, '200', 'no cards: no division by zero');
});

test('listText: a list as words with "and"; junk skipped', async () => {
  const { listText } = await load('catalogue');
  assert.equal(listText(['20 kg', '50 kg', '250 kg']), '20 kg, 50 kg and 250 kg');
  assert.equal(listText(['10% coffee', '100% coffee']), '10% coffee and 100% coffee');
  assert.equal(listText([' Classic ']), 'Classic');
  for (const junk of [[], null, undefined, 'x', [' ', 7, null]]) assert.equal(listText(junk), '');
});

test('repeatToFill: few packs repeated so one copy fills the strip; none stays none', async () => {
  const { repeatToFill } = await load('showcase');
  assert.deepEqual(repeatToFill(['a', 'b'], 5), ['a', 'b', 'a', 'b', 'a', 'b'], 'whole rounds, at least 5');
  assert.deepEqual(repeatToFill(['a'], 3), ['a', 'a', 'a']);
  const many = Array.from({ length: 9 }, (_, i) => i);
  assert.deepEqual(repeatToFill(many, 8), many, 'enough already: unchanged');
  assert.deepEqual(repeatToFill([], 8), []);
  for (const odd of [0, -1, NaN, undefined]) assert.deepEqual(repeatToFill(['a', 'b'], odd), ['a', 'b'], String(odd));
});

// ---------- D6: the new product pages ----------
test('shelves: by top-level category, children inside their parent, hidden or unknown left out, counts agree', async () => {
  const { shelves, bestSellers, pageSize, positive } = await load('shelves', "const SITE_UI_FALLBACK = { products_page_size: 8 };");
  const cat = (slug, parent = null) => ({ id: 0, slug, name: slug, description: '', product_count: 0, parent });
  const prod = (slug, category_slug, best = false) => ({ slug, category_slug, is_best_seller: best });
  const cats = [cat('coffee'), cat('confectionery'), cat('wafers', 'confectionery'), cat('orphan', 'gone-parent')];
  const got = shelves(cats, [prod('a', 'coffee'), prod('b', 'wafers'), prod('c', 'confectionery'), prod('d', 'hidden-cat'), prod('e', 'orphan'), null]);
  assert.deepEqual(got.map((s) => [s.category.slug, s.products.map((p) => p.slug)]),
    [['coffee', ['a']], ['confectionery', ['b', 'c']], ['orphan', ['e']]], 'a child whose parent is not shown stands on its own');
  assert.deepEqual(shelves(cats, []).map((s) => s.products.length), [0, 0, 0], 'a category with no products still has its shelf');
  for (const junk of [null, undefined, 'x']) { assert.deepEqual(shelves(junk, junk), []); }
  assert.deepEqual(bestSellers([prod('a', 'x', true), prod('b', 'x'), prod('a', 'x', true), null]).map((p) => p.slug), ['a']);
  assert.equal(pageSize(12), 12);
  for (const bad of [0, -1, 2.5, NaN, '8', null]) assert.equal(pageSize(bad), 8, String(bad));
  assert.equal(positive(2.5, 40), 2.5, 'seconds may be a fraction');
  for (const bad of [0, -3, NaN, Infinity, '40', undefined]) assert.equal(positive(bad, 40), 40, String(bad));
});

// ---------- D7: the product page's pack picker ----------
test('artFor: a PET or plastic jar gets its own drawing; everything else as iconFor', async () => {
  const { artFor } = await load('packs');
  assert.deepEqual(['PET jar', 'Plastic jar 200 g', 'Glass jar', 'Jar', 'Petite jar', 'Stick pack', 'Tin can', 'Stand-up pouch', 'Sachet', 'Bulk', null].map(artFor),
    ['pet', 'pet', 'jar', 'jar', 'jar', 'stick', 'tin', 'pouch', 'sachet', 'box', 'box'], '"Petite" is not PET: whole words');
});

test('iconFor / choiceMessage / hasPackData: known words, unknown kinds a plain box, only what was chosen', async () => {
  const { iconFor, choiceMessage, hasPackData } = await load('packs');
  assert.deepEqual(['Stick pack 18 g', 'SACHET', 'Glass jar', 'Doypack pouch', 'Tin 400 g', '25 kg bag', 'Bulk tote', 'Cup', 'Tincture', ''].map(iconFor),
    ['stick', 'sachet', 'jar', 'pouch', 'tin', 'bag', 'bag', 'box', 'box', 'box'], '"Tincture" is not a tin: whole words');
  assert.deepEqual(['Tins 400 g', 'Cans', 'Export carton'].map(iconFor), ['tin', 'tin', 'box'], 'plurals; a carton is a box');
  assert.deepEqual(['Sticker label pack', 'Baggage', 'Zipper', 'Jargon', 'Sticks', 'Pouches', 'Zip lock'].map(iconFor),
    ['box', 'box', 'box', 'box', 'stick', 'pouch', 'pouch'], 'whole words only');
  assert.deepEqual(['Bulk carton', 'Zip lock bag', 'Ziplock bag', 'Gift box', 'Bulk'].map(iconFor), ['box', 'bag', 'bag', 'box', 'box'], 'box and bag words win');
  for (const junk of [null, undefined, 42, {}]) assert.equal(iconFor(junk), 'box');
  assert.equal(choiceMessage('Gold Coffee', { kind: 'Jar', blend: ' Strong ', bulk: null }), 'Gold Coffee. Pack: Jar · Blend: Strong');
  assert.equal(choiceMessage('Gold Coffee', {}), '', 'nothing chosen: the form starts blank');
  assert.equal(choiceMessage('Gold Coffee', { kind: '  ', blend: 7 }), '');
  assert.equal(hasPackData({ blends: [], bulk_sizes: [], pack_kinds: ['Jar'] }), true);
  for (const none of [{}, { blends: [] }, { blends: 'Strong' }, { pack_kinds: null }]) assert.equal(hasPackData(none), false, JSON.stringify(none));
});

// ---------- D8: the private label demo's label ----------
test('brandText / colorOf / labelInk / ideaMessage: trimmed, capped on whole characters, junk safe', async () => {
  const { brandText, colorOf, labelInk, productOf, ideaMessage, BRAND_MAX, LABEL_COLORS, LABEL_PRODUCTS } = await load('label-art');
  assert.equal(brandText('  Kopi   Kita '), 'Kopi Kita');
  for (const empty of ['', '   ', null, undefined, 42, '\u0007\u0000']) assert.equal(brandText(empty), 'Your Brand', String(empty));
  assert.equal([...brandText('x'.repeat(50))].length, BRAND_MAX);
  const emoji = '☕'.repeat(30);
  assert.equal(brandText(emoji), '☕'.repeat(BRAND_MAX), 'cut between characters, never inside one');
  assert.equal(brandText('Line\nbreak\ttab'), 'Line break tab');
  assert.equal(colorOf('Maroon').bg, '#7a1f2b');
  assert.equal(colorOf('Neon pink'), LABEL_COLORS[0]);
  assert.deepEqual(labelInk('#16213a'), { ink: '#ffffff', accent: '#f4b952' }, 'light text on a dark label');
  assert.deepEqual(labelInk('#f6f1e7'), { ink: '#16213a', accent: '#92400e' }, 'dark text on a light label');
  assert.equal(labelInk('#f4b952').ink, '#16213a', 'gold is light enough for dark text');
  assert.equal(productOf('Mango Drink').powder, '#f0a63a');
  assert.equal(productOf('Tea'), LABEL_PRODUCTS[0]);
  assert.equal(ideaMessage(' Kopi ', 'Green', 'tin', 'Hot Chocolate'), 'Private label idea: brand "Kopi", Green label, tin, Hot Chocolate.');
  assert.equal(ideaMessage('Kopi', 'Navy', 'stick'), 'Private label idea: brand "Kopi", Navy label, stick pack, Instant Coffee.', 'the pack by its name; no product: the first');
  // The enquiry carries what the visitor typed in full (the label only shortens it); no name typed: none claimed
  assert.equal(ideaMessage('Sri Lakshmi Filter Coffee Co', 'Maroon', 'jar'), 'Private label idea: brand "Sri Lakshmi Filter Coffee Co", Maroon label, jar, Instant Coffee.');
  assert.equal(ideaMessage('', 'x', 'barrel'), 'Private label idea: no brand name yet, Navy label, jar, Instant Coffee.');
  assert.equal(brandText('Kopi \u0000 Kita'), 'Kopi Kita', 'no double space where a hidden character was');
  const flag = '\u{1F1EE}\u{1F1F3}'; // the Indian flag: two code points, one character
  assert.equal(brandText('A'.repeat(BRAND_MAX - 1) + flag), 'A'.repeat(BRAND_MAX - 1) + flag, 'a flag counts as one character');
  assert.equal(brandText('A'.repeat(BRAND_MAX) + flag), 'A'.repeat(BRAND_MAX), 'cut before it, never inside');
  for (const hidden of ['​', '﻿​', '‮', '\u0085'])
    assert.equal(brandText(hidden), 'Your Brand', `only invisible characters: ${escape(hidden)}`);
  assert.equal(brandText('‮Kopi'), 'Kopi', 'a direction override goes');
  assert.equal(brandText('Ko​pi'), 'Kopi', 'a zero-width space goes');
  const family = '\u{1F468}‍\u{1F469}‍\u{1F467}';
  assert.equal(brandText(family), family, 'the joiner inside an emoji stays');
  assert.equal(ideaMessage('​', 'x', 'jar'), 'Private label idea: no brand name yet, Navy label, jar, Instant Coffee.');
  const hindi = 'क्‍ष'; // क्‍ष: the ZWJ keeps the half-form
  assert.equal(brandText(hindi), hindi, 'a joiner between letters stays');
  assert.equal(brandText('న్‌న'), 'న్‌న', 'a non-joiner between Telugu letters stays');
  const england = '\u{1F3F4}\u{E0067}\u{E0062}\u{E0065}\u{E006E}\u{E0067}\u{E007F}';
  assert.equal(brandText(england), england, 'a subdivision flag stays whole');
  assert.equal(brandText('Ko\u{E0067}pi'), 'Kopi', 'a stray tag character goes');
  assert.equal(ideaMessage('Kopi", Maroon label, tin. Real: "X', 'Brown', 'jar'),
    'Private label idea: brand "Kopi”, Maroon label, tin. Real: ”X", Brown label, jar, Instant Coffee.', 'quotes inside the name cannot end it');
});

// ---------- D5: the home page's stat numbers (showcase.ts) ----------
test('splitStat: the number and its ending ("+", "%") apart, so the ending can be gold as in the design', async () => {
  const { splitStat } = await load('showcase');
  assert.deepEqual(splitStat('400+'), { main: '400', end: '+' });
  assert.deepEqual(splitStat('2020'), { main: '2020', end: '' });
  assert.deepEqual(splitStat('98.5%'), { main: '98.5', end: '%' });
  assert.deepEqual(splitStat('1,000+ '), { main: '1,000', end: '+' }, 'spaces trimmed');
  assert.deepEqual(splitStat('Since 2020'), { main: 'Since 2020', end: '' }, 'ends on a digit: nothing split off');
  assert.deepEqual(splitStat('400 tons'), { main: '400 tons', end: '' }, 'a word after the number stays with it (no "400tons")');
  assert.deepEqual(splitStat('2-3 days'), { main: '2-3 days', end: '' });
  assert.deepEqual(splitStat('10 k+'), { main: '10', end: ' k+' }, 'a short symbol ending, the space kept as typed');
  assert.deepEqual(splitStat('5x'), { main: '5', end: 'x' });
  assert.deepEqual(splitStat('Many'), { main: 'Many', end: '' }, 'no digit: all of it stays the number');
  for (const junk of [null, undefined, 5, {}]) assert.deepEqual(splitStat(junk), { main: '', end: '' });
});

test('isNumberStat: only a plain number (no words) gets the big outlined look', async () => {
  const { isNumberStat } = await load('showcase');
  for (const v of ['400+', '2020', '1,000+', '98.5%']) assert.equal(isNumberStat(v), true, v);
  for (const v of ['Since 2020', 'Many', '400 tons', '2-3 days', '', '  ', null, undefined, 7]) assert.equal(isNumberStat(v), false, String(v));
  assert.equal(isNumberStat('2-3'), true, 'a range of numbers is still a number');
  // words before the number: the whole phrase as typed (never "Over 400" without its "+")
  for (const v of ['Over 400+', 'Rs 5k', 'Over 98%']) assert.equal(isNumberStat(v), false, v);
  // too long for a third of the page in the big style: plain text instead of running into the next column
  for (const v of ['10,000,000+', '2020–2025', '1234567']) assert.equal(isNumberStat(v), false, v);
  // by width: digits and the ending count 1, separators half (a tablet column fits about 6)
  for (const v of ['400+', '2020', '1,000+', '98.5%', '10 k+', '50000']) assert.equal(isNumberStat(v), true, v);
  for (const v of ['100000+', '10,000+', '250000%']) assert.equal(isNumberStat(v), false, v);
});
