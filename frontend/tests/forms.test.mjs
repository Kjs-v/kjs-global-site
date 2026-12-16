// Form helpers: phone code and country pickers, the in-page file preview (Excel, CSV, Word), the Reporting To
// search, the calendar's month arrows and the password eye.
// Run with the others: npm test (from frontend/). The harness (compile, load) is in _load.mjs.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { srcFile, load } from './_load.mjs';

// ---------- phone code and country pickers (UI step 7) ----------
const countriesData = readFileSync(srcFile('countries-data.ts'), 'utf8').replace('export const', 'const');
const countriesLib = await load('countries', '', countriesData);
const { filterCountries, composePhone, splitPhone, phoneLooksValid, countryByName, COUNTRIES } = countriesLib;
const names = (list) => list.map((c) => c.name);

test('countries: every country / region once, with a phone code', () => {
  assert.ok(COUNTRIES.length > 240);
  assert.equal(new Set(COUNTRIES.map((c) => c.code)).size, COUNTRIES.length);
  assert.ok(COUNTRIES.every((c) => /^[A-Z]{2}$/.test(c.code) && /^\d{1,4}$/.test(c.dial) && c.name));
});

test('picker search: a letter shows the countries starting with it', () => {
  const a = filterCountries('a');
  // Accents don't count (Åland Islands is an A); later words don't count for one letter
  assert.ok(a.length > 5 && a.every((c) => c.name.normalize('NFD').toLowerCase().startsWith('a')), names(a).join());
  assert.ok(names(filterCountries('ind')).includes('India'));
  assert.ok(names(filterCountries('emirates')).includes('United Arab Emirates')); // a later word too
});

test('picker search: a digit (with or without +) shows the codes starting with it', () => {
  const nine = filterCountries('9');
  assert.ok(nine.length > 5 && nine.every((c) => c.dial.startsWith('9')));
  assert.ok(names(filterCountries('+91')).includes('India'));
  assert.ok(names(filterCountries('97')).includes('United Arab Emirates'));
  assert.equal(filterCountries('').length, COUNTRIES.length);
});

test('composePhone saves "+code number"; an empty number saves nothing', () => {
  assert.equal(composePhone('91', ' 98765 43210 '), '+91 98765 43210');
  assert.equal(composePhone('91', '   '), '');
});

test('splitPhone reads a saved phone back (main country for shared codes)', () => {
  assert.deepEqual(splitPhone('+971 50 123 4567'), { code: 'AE', number: '50 123 4567' });
  assert.deepEqual(splitPhone('+1 415 555 0100'), { code: 'US', number: '415 555 0100' });
  assert.deepEqual(splitPhone('+1 416 555 0100', 'CA'), { code: 'CA', number: '416 555 0100' }); // keeps the picked one
  assert.deepEqual(splitPhone('98765 43210'), { code: 'IN', number: '98765 43210' }); // old numbers without a code
  assert.deepEqual(splitPhone(''), { code: 'IN', number: '' });
  // Saved without a space after the code: the code is found, the number keeps its own digits (review)
  assert.deepEqual(splitPhone('+919876543210'), { code: 'IN', number: '9876543210' });
  assert.deepEqual(splitPhone('+971501234567'), { code: 'AE', number: '501234567' });
});

test('phoneLooksValid: digits and spaces, 6 to 15 digits counting the code, like the server (empty is fine)', () => {
  for (const ok of ['', '98765 43210', '50-123-4567', '(020) 7946 0958']) assert.ok(phoneLooksValid(ok, '91'), ok);
  for (const bad of ['abc123', '123', '98765x43210']) assert.ok(!phoneLooksValid(bad, '91'), bad);
  // 13 digits: fine with +91 (15 in all), too long with +971 (16 in all), as the server counts (review)
  assert.ok(phoneLooksValid('1234567890123', '91'));
  assert.ok(!phoneLooksValid('1234567890123', '971'));
});

test('countryByName finds a saved country (the country field stores the name)', () => {
  assert.equal(countryByName('United Arab Emirates')?.code, 'AE');
  assert.equal(countryByName('Atlantis'), undefined);
});

test('savedPhoneOk: a remembered phone passes the same rule as the server, or must be typed again (PR #16 review)', () => {
  const { savedPhoneOk } = countriesLib;
  for (const ok of ['', '+91 98765 43210', '9876543210', '+44 (020) 7946 0958']) assert.ok(savedPhoneOk(ok), ok);
  for (const bad of ['call me after 6', '12345', '+1 2345 6789 0123 4567']) assert.ok(!savedPhoneOk(bad), bad);
});

test('country names are stored right, accents included (no garbled text), and are found by search', () => {
  assert.ok(!COUNTRIES.some((c) => /Ã|â€/.test(c.name)), COUNTRIES.filter((c) => /Ã|â€/.test(c.name)).map((c) => c.name).join());
  assert.ok(names(filterCountries('türk')).includes('Türkiye'));
  assert.ok(names(filterCountries('reunion')).includes('Réunion'));
});

// ---------- in-page file preview (shared/lib/preview.ts, order boards PR 2) ----------
const previewLib = await load('preview');
const { previewKind, colName } = previewLib;

test('previewKind: how each uploaded type is shown', () => {
  const k = (name, content_type) => previewKind({ name, content_type });
  assert.equal(k('po.pdf', 'application/pdf'), 'pdf');
  assert.equal(k('label.PNG', 'image/png'), 'image');
  assert.equal(k('prices.csv', 'text/csv'), 'sheet');
  assert.equal(k('plan.XLSX', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'), 'sheet');
  assert.equal(k('old.xls', 'application/vnd.ms-excel'), 'none'); // old Excel can't be read in the browser: Download
  assert.equal(k('spec.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'), 'word');
  assert.equal(k('notes.txt', 'text/plain'), 'text');
  for (const [n, t] of [['old.doc', 'application/msword'], ['all.zip', 'application/zip'], ['noext', 'text/plain']]) {
    assert.equal(k(n, t), 'none', n);
  }
});

test('colName: Excel column letters', () => {
  assert.deepEqual([0, 1, 25, 26, 27, 51, 52, 701, 702].map(colName), ['A', 'B', 'Z', 'AA', 'AB', 'AZ', 'BA', 'ZZ', 'AAA']);
});

test('safeLinks: only web and email links keep their address in a Word preview', () => {
  const { safeLinks } = previewLib;
  assert.equal(safeLinks('<a href="https://kjsindia.com">a</a>'), '<a href="https://kjsindia.com">a</a>');
  assert.equal(safeLinks('<a href="mailto:x@y.in">m</a>'), '<a href="mailto:x@y.in">m</a>');
  for (const bad of ['javascript:alert(1)', 'JavaScript:alert(1)', ' javascript:x', 'java\tscript:x', 'data:text/html,x', 'vbscript:x', '//evil.com', 'file:///c:/x']) {
    assert.equal(safeLinks(`<a href="${bad}">b</a>`), '<a>b</a>', bad);
  }
});

test('safeLinks: jumps inside the document (footnotes, contents) keep working', () => {
  const { safeLinks } = previewLib;
  assert.equal(safeLinks('<a href="#footnote-1">1</a>'), '<a href="#footnote-1">1</a>');
  assert.equal(safeLinks('<a href="#x&quot;y">b</a>'), '<a>b</a>');
});

// ---------- Excel and CSV preview, read in the browser (shared/lib/preview.ts, FilePreview.tsx) ----------
const { cellText, numberText, limitRows, excelSheets, parseCsv, csvDelimiter, decodeCsv, csvSheets, ExcelNumber } = previewLib;

test('cellText: dates in UTC the Indian way, times alone, yes/no, text', () => {
  assert.equal(cellText(new Date(Date.UTC(2026, 10, 20))), '20-Nov-2026');
  assert.equal(cellText(new Date(Date.UTC(2026, 10, 20, 14, 30))), '20-Nov-2026 14:30');
  assert.equal(cellText(new Date(Date.UTC(1899, 11, 31, 9, 5))), '09:05'); // a time alone: Excel's day 0
  assert.equal(cellText(new Date(Date.UTC(1899, 11, 30, 9, 5, 7))), '09:05:07');
  assert.equal(cellText(new Date(NaN)), '');
  assert.equal(cellText(new Date(Date.UTC(1904, 0, 1, 12))), '12:00'); // a time alone in an old Mac (1904) file
  assert.equal(cellText(new Date(Date.UTC(1904, 0, 1))), '01-Jan-1904'); // a real date that day stays a date
  assert.equal(cellText(new Date(Date.UTC(2026, 10, 20, 14, 29, 59, 999.7))), '20-Nov-2026 14:30'); // rounded, not cut
  assert.equal(cellText(new Date(Date.UTC(1899, 11, 31, 23, 59, 59, 600))), '00:00'); // a time alone stays a time
  assert.equal(cellText(new Date(Date.UTC(1904, 0, 1, 23, 59, 59, 600))), '00:00');
  assert.equal(cellText(new Date(Date.UTC(2026, 0, 1, 23, 59, 59, 600))), '02-Jan-2026'); // a real date rolls over, as Excel
  assert.equal(cellText(true), 'TRUE');
  assert.equal(cellText(false), 'FALSE');
  assert.equal(cellText(null), '');
  assert.equal(cellText('  चाय ₹120  '), 'चाय ₹120');
  assert.equal(cellText('x'.repeat(2000)).length, 500);
});

test('numberText: whole numbers exactly as written, float noise like Excel', () => {
  assert.equal(cellText(new ExcelNumber('12345678901234567')), '12345678901234567'); // no lost digits
  assert.equal(numberText('9876543210'), '9876543210');
  assert.equal(numberText('-42'), '-42');
  assert.equal(numberText('0.30000000000000004'), '0.3');
  assert.equal(numberText('0.125'), '0.125'); // 12.5% shows as 0.125: formats are not applied
  assert.equal(numberText('1.23E-7'), '1.23e-7');
  assert.equal(numberText('1234.5'), '1234.5');
  assert.equal(numberText('NaN?'), 'NaN?'); // not a number: shown as it is
});

test('limitRows: rows and columns cut at the limit, empty ends dropped, empty rows inside kept', () => {
  const L = { rows: 3, cols: 2, sheets: 20, cell: 500 };
  assert.deepEqual(limitRows([['a', ''], [], ['b'], [], ['']], L), { rows: [['a'], [], ['b']], cut: false });
  assert.deepEqual(limitRows([['1'], ['2'], ['3'], ['4']], L), { rows: [['1'], ['2'], ['3']], cut: true });
  assert.equal(limitRows([['1'], ['2'], ['3'], [''], [], ['late']], L).cut, true); // more after empty rows
  assert.equal(limitRows([['1'], ['2'], ['3'], [''], []], L).cut, false); // only empty rows after: not cut
  assert.deepEqual(limitRows([['a', 'b', 'c']], L), { rows: [['a', 'b']], cut: true });
  assert.deepEqual(limitRows([['a', 'b', '', '']], L), { rows: [['a', 'b']], cut: false }); // padding is no column
  assert.deepEqual(limitRows([['a', '', '', 'far']], L), { rows: [['a']], cut: true }); // a far cell: cut
  assert.deepEqual(limitRows([[], [], [], ['late']], L), { rows: [], cut: true }); // empty start: "first rows are empty"
});

test('parseCsv: quotes, separators, line breaks, cells as written', () => {
  assert.deepEqual(parseCsv('a,b\r\n1,2\n'), [['a', 'b'], ['1', '2']]);
  assert.deepEqual(parseCsv('"x, y","say ""hi""",z\n'), [['x, y', 'say "hi"', 'z']]);
  assert.deepEqual(parseCsv('"line\none",2\n'), [['line\none', '2']]); // a line break inside quotes
  assert.deepEqual(parseCsv('code,date\n1-2,03/04\n'), [['code', 'date'], ['1-2', '03/04']]); // never a date
  assert.deepEqual(parseCsv('5" pipe,x\n'), [['5" pipe', 'x']]); // a quote inside a cell is just a character
  assert.deepEqual(parseCsv('a,b\n\nc,d'), [['a', 'b'], [], ['c', 'd']]); // no line break at the end: last row kept
  assert.deepEqual(parseCsv(''), []);
  assert.equal(csvDelimiter('a;b;c\n1,5;2;3'), ';');
  assert.equal(csvDelimiter('a\tb\n'), '\t');
  assert.equal(csvDelimiter('"a;b",c\n'), ','); // separators inside quotes don't count
  assert.equal(csvDelimiter('just one column\n'), ',');
  assert.equal(csvDelimiter('Pipe 2" dia;Size;Qty\na;b;c'), ';'); // an inch mark is no quote
  assert.equal(csvDelimiter('"a"";b"\tc\td\n'), '\t'); // "" inside quotes, then tabs
});

test('CSV files: ₹ and Hindi in UTF-8 (BOM dropped), Windows-encoded files too', () => {
  const utf8 = new TextEncoder().encode('﻿नाम,कीमत\nचाय,₹120\n');
  assert.deepEqual(csvSheets(utf8), [{ name: 'Sheet1', rows: [['नाम', 'कीमत'], ['चाय', '₹120']], cut: false }]);
  const win = new Uint8Array([0x43, 0x61, 0x66, 0xe9, 0x3b, 0x80, 0x35, 0x0a]); // "Café;€5" in Windows-1252
  assert.equal(decodeCsv(win), 'Café;€5\n');
  assert.deepEqual(csvSheets(win)[0].rows, [['Café', '€5']]);
  const utf16 = new Uint8Array([0xff, 0xfe, 0x61, 0, 0x2c, 0, 0x39, 0x09, 0x0a, 0]); // "a,ह" in UTF-16 (Excel "Unicode Text")
  assert.deepEqual(csvSheets(utf16)[0].rows, [['a', 'ह']]);
});

test('Excel preview: a real .xlsx read by read-excel-file (as the page does), formats not applied', async () => {
  const { default: readExcelFile } = await import('read-excel-file/universal-single-thread');
  const file = readFileSync(fileURLToPath(new URL('./fixtures/preview.xlsx', import.meta.url)));
  const buf = file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength); // an ArrayBuffer, as the page passes
  const sheets = excelSheets(await readExcelFile(buf, { parseNumber: (text) => new ExcelNumber(text) }));
  assert.deepEqual(sheets.map((s) => s.name), ['Prices', 'Notes']);
  const cells = Object.fromEntries(sheets[0].rows.slice(1).map(([k, v]) => [k, v ?? '']));
  assert.equal(cells.pct, '0.125'); // 12.5% in Excel: the format is not applied
  assert.equal(cells.money, '1234.5');
  assert.equal(cells.id, '987654321012345'); // 15 digits: the most Excel itself keeps
  assert.equal(cells.float, '0.3');
  assert.equal(cells.day, '20-Nov-2026');
  assert.equal(cells.stamp, '20-Nov-2026 14:30');
  assert.equal(cells.clock, '09:05');
  assert.equal(cells.yes, 'TRUE');
  assert.equal(cells.hindi, 'चाय ₹120');
  assert.equal(cells.code, '1-2');
  assert.notEqual(cells.formula, '=B3*2'); // never the formula itself
  assert.deepEqual(sheets[1], { name: 'Notes', rows: [['ok']], cut: false });
  // Sheets past the limit are not shown
  assert.equal(excelSheets([{ sheet: 'A', data: [] }, { sheet: 'B', data: [] }], { rows: 9, cols: 9, sheets: 1, cell: 500 }).length, 1);
});

// Every package comes from npm: a package downloaded from another website can stop the server's build (SheetJS
// came from cdn.sheetjs.com, which our server can't reach: every deploy hung at npm ci).
test('package-lock: every package comes from registry.npmjs.org; no SheetJS', () => {
  const lock = JSON.parse(readFileSync(fileURLToPath(new URL('../package-lock.json', import.meta.url)), 'utf8'));
  const outside = Object.entries(lock.packages)
    .filter(([, p]) => p.resolved && !p.resolved.startsWith('https://registry.npmjs.org/'))
    .map(([name, p]) => `${name} from ${p.resolved}`);
  assert.deepEqual(outside, [], 'a package from outside npm');
  assert.equal(lock.packages['node_modules/xlsx'], undefined);
});

// ---------- Reporting To search (shared/lib/people.ts) ----------
const { matchPeople, enterPick } = await load('shared/lib/people'); // a path: features/chat has a people.ts too

test('matchPeople: finds by name or employee code, any case; starts-with first; at most 8', () => {
  const people = [
    { id: 1, name: 'Ravi Kumar', employee_code: 'E-104' },
    { id: 2, name: 'Arjun Ravichandran', employee_code: 'E-201' },
    { id: 3, name: 'Meena Iyer', employee_code: 'KJS-007' },
  ];
  assert.deepEqual(matchPeople(people, 'ravi').map((p) => p.id), [1, 2]); // "Ravi…" before "…ravi…"
  assert.deepEqual(matchPeople(people, 'kjs-0').map((p) => p.id), [3]); // by employee code
  assert.deepEqual(matchPeople(people, '  MEENA ').map((p) => p.id), [3]);
  assert.deepEqual(matchPeople(people, 'zz'), []);
  const many = Array.from({ length: 20 }, (_, i) => ({ id: i, name: `Person ${i}` }));
  assert.equal(matchPeople(many, '').length, 8);
});

test('enterPick: Enter picks only a highlighted match, never the first one by itself', () => {
  const m = [{ id: 1, name: 'Ravi' }, { id: 2, name: 'Meena' }];
  assert.equal(enterPick(-1, m), null); // just focused, nothing typed or highlighted
  assert.equal(enterPick(1, m).id, 2);
  assert.equal(enterPick(0, []), null); // nothing matches
});

// ---------- attendance time helpers: the calendar's month arrows, the week, the List view's times ----------
// addDays is the same as in shared/ui/ui.tsx; "today" in IST is fixed to Thursday 10 Dec 2026
const { shiftMonth, getMondayIST, weekRangeLabel, elapsedToday, format12h, formatHoursHM, round2 } = await load('features/attendance/time', `
function addDays(iso, n) { const [y, m, d] = iso.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10); }
function todayIST() { return '2026-12-10'; }`);

test('shiftMonth goes back from January to December of the year before', () => {
  assert.deepEqual(shiftMonth({ year: 2027, month: 1 }, -1), { year: 2026, month: 12 });
});

test('shiftMonth goes forward from December to January of the year after', () => {
  assert.deepEqual(shiftMonth({ year: 2026, month: 12 }, 1), { year: 2027, month: 1 });
});

test('shiftMonth moves a normal month within the same year', () => {
  assert.deepEqual(shiftMonth({ year: 2026, month: 6 }, -1), { year: 2026, month: 5 });
  assert.deepEqual(shiftMonth({ year: 2026, month: 6 }, 1), { year: 2026, month: 7 });
});

test('shiftMonth handles a jump of a whole year or more', () => {
  assert.deepEqual(shiftMonth({ year: 2026, month: 3 }, 12), { year: 2027, month: 3 });
  assert.deepEqual(shiftMonth({ year: 2026, month: 3 }, -15), { year: 2024, month: 12 });
});

test('getMondayIST: a Monday stays, any other day goes back to its Monday, Sunday to the Monday before', () => {
  assert.equal(getMondayIST('2026-12-07'), '2026-12-07'); // Monday
  assert.equal(getMondayIST('2026-12-10'), '2026-12-07'); // Thursday
  assert.equal(getMondayIST('2026-12-13'), '2026-12-07'); // Sunday: the week ends on Sunday
});

test('getMondayIST crosses into the month and year before', () => {
  assert.equal(getMondayIST('2027-01-01'), '2026-12-28'); // Friday, new year
  assert.equal(getMondayIST('2027-01-03'), '2026-12-28'); // Sunday, new year
  assert.equal(getMondayIST('2026-03-01'), '2026-02-23'); // Sunday, 1st of the month
  assert.equal(getMondayIST('2028-03-01'), '2028-02-28'); // Wednesday, after 29 Feb of a leap year
});

test('getMondayIST with no date or an empty one takes today in IST', () => {
  assert.equal(getMondayIST(), '2026-12-07');
  assert.equal(getMondayIST(''), '2026-12-07');
});

test('weekRangeLabel: Monday to Sunday as dd-Mon-yyyy, across a year end too', () => {
  assert.equal(weekRangeLabel('2026-12-07'), '07-Dec-2026 - 13-Dec-2026');
  assert.equal(weekRangeLabel('2026-12-28'), '28-Dec-2026 - 03-Jan-2027');
  assert.equal(weekRangeLabel('2026-02-23'), '23-Feb-2026 - 01-Mar-2026');
});

// `now` is a UTC instant; IST is UTC+5:30
const today = (over = {}) => ({ day: '2026-12-13', check_in: '09:00', check_out: null, status: 'present', hours: 0, shift: '', is_available: true, ...over });

test('elapsedToday: nothing when not checked in, no data, or no check-in time', () => {
  const now = new Date('2026-12-13T05:15:30Z');
  assert.equal(elapsedToday(null, true, now), null);
  assert.equal(elapsedToday(today(), false, now), null);
  assert.equal(elapsedToday(today({ check_in: null }), true, now), null);
});

test('elapsedToday: from the check-in to now, in IST, with seconds', () => {
  assert.equal(elapsedToday(today(), true, new Date('2026-12-13T05:15:30Z')), '01:45:30 Hrs'); // 10:45:30 IST
});

test('elapsedToday adds the finished sessions to the one still open (the last "in")', () => {
  const punches = [{ type: 'in', time: '09:00' }, { type: 'out', time: '11:00' }, { type: 'in', time: '12:00' }];
  assert.equal(elapsedToday(today({ punches }), true, new Date('2026-12-13T08:00:00Z')), '03:30:00 Hrs'); // 13:30 IST
  // Only "out" punches: the open session starts at check_in
  assert.equal(elapsedToday(today({ punches: [{ type: 'out', time: '08:00' }] }), true, new Date('2026-12-13T04:30:00Z')), '01:00:00 Hrs');
});

test('elapsedToday never goes below zero, and starts again at midnight IST (no overnight shifts)', () => {
  assert.equal(elapsedToday(today({ check_in: '11:00' }), true, new Date('2026-12-13T05:00:00Z')), '00:00:00 Hrs'); // 10:30 IST
  assert.equal(elapsedToday(today({ check_in: '00:00' }), true, new Date('2026-12-12T18:45:10Z')), '00:15:10 Hrs'); // 00:15:10 IST
  assert.equal(elapsedToday(today({ check_in: '23:00' }), true, new Date('2026-12-12T18:45:10Z')), '00:00:00 Hrs');
  assert.equal(elapsedToday(today({ check_in: '23:00' }), true, new Date('2026-12-13T18:29:59Z')), '00:59:59 Hrs'); // 23:59:59 IST
});

test('format12h: 24-hour "HH:MM" to "hh:MM AM/PM"', () => {
  assert.equal(format12h('00:00'), '12:00 AM');
  assert.equal(format12h('09:05'), '09:05 AM');
  assert.equal(format12h('12:00'), '12:00 PM');
  assert.equal(format12h('23:59'), '11:59 PM');
  assert.equal(format12h('13:30:45'), '01:30 PM'); // seconds are dropped
});

test('formatHoursHM: decimal hours to "HH:MM", rounded to the minute', () => {
  assert.equal(formatHoursHM(6.5), '06:30');
  assert.equal(formatHoursHM(0), '00:00');
  assert.equal(formatHoursHM(8.999), '09:00');
  assert.equal(formatHoursHM(23.9833), '23:59');
  assert.equal(formatHoursHM(-1.5), '-2:-30'); // the page only calls it for hours > 0
});

test('round2 rounds to two decimals', () => {
  assert.equal(round2(0.125), 0.13);
  assert.equal(round2(9.5 - 9.0), 0.5);
  assert.equal(round2(0), 0);
  assert.equal(round2(1.2345), 1.23);
});

// ---------- passwordView: the show/hide eye on password boxes ----------
const { passwordView } = await load('password-toggle');

test('passwordView hides the password at first and offers to show it', () => {
  assert.deepEqual(passwordView(false), { type: 'password', label: 'Show password', icon: 'eye' });
});

test('passwordView shows the password as text and offers to hide it', () => {
  assert.deepEqual(passwordView(true), { type: 'text', label: 'Hide password', icon: 'eyeOff' });
});

// ---------- drafts of half-filled portal forms (shared/lib/drafts.ts) ----------
const drafts = await load('shared/lib/drafts');
// A localStorage stand-in (Map), with an optional "storage full" switch
function fakeStore() {
  const m = new Map();
  const s = {
    full: false,
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => { if (s.full) throw new Error('QuotaExceededError'); m.set(k, String(v)); },
    removeItem: (k) => { m.delete(k); },
    key: (i) => [...m.keys()][i] ?? null,
    get length() { return m.size; },
    map: m,
  };
  return s;
}
const HOUR = 3_600_000;

test('drafts: what is typed comes back within draft_hours, and is gone after', () => {
  const s = fakeStore();
  const key = drafts.draftKey(7, 'new-lead');
  drafts.writeDraft(s, key, { name: 'Asha', city: 'Pune' }, 0);
  assert.deepEqual(drafts.readDraft(s, key, 8, 8 * HOUR - 1), { name: 'Asha', city: 'Pune' });
  assert.equal(drafts.readDraft(s, key, 8, 8 * HOUR + 1), null);
  assert.equal(s.getItem(key), null); // an old draft is removed when read
});

test('drafts: one per person and form, so another account in this browser never gets mine', () => {
  assert.notEqual(drafts.draftKey(7, 'new-lead'), drafts.draftKey(8, 'new-lead'));
  assert.notEqual(drafts.draftKey(7, 'edit-user-1'), drafts.draftKey(7, 'edit-user-2'));
});

test('drafts: passwords, PINs, OTPs, card numbers and picked files are never kept', () => {
  const s = fakeStore();
  const key = drafts.draftKey(1, 'f');
  drafts.writeDraft(s, key, { name: 'Ravi', password: 'x', newPassword: 'y', pin: '1234', otp: '9', card_number: '4111', cvv: '1', upi_id: 'a@b', nested: { apiToken: 't', note: 'ok' } }, 0);
  const raw = s.getItem(key);
  for (const secret of ['"x"', '"y"', '1234', '4111', 'a@b', '"t"']) assert.ok(!raw.includes(secret), `${secret} was kept`);
  assert.deepEqual(drafts.readDraft(s, key, 8, 1), { name: 'Ravi', nested: { note: 'ok' } });
  // Whole words only: these are not secrets
  for (const fine of ['shipping', 'spinner', 'passenger', 'compass', 'topic', 'description'])
    assert.equal(drafts.isSecretField(fine), false, fine);
  // A picked file is left out, the rest of the list stays
  const file = new Blob(['hi']);
  assert.deepEqual(drafts.keepable({ files: [file, 'a.pdf'], logo: file, title: 'T' }), { files: ['a.pdf'], title: 'T' });
});

test('drafts: the form gets back the kept fields over its start, so a left-out field keeps its start value', () => {
  const start = { name: '', password: '', role: 'employee', added_later: 'x' };
  assert.deepEqual(drafts.restoredValue(start, { name: 'Asha', role: 'admin' }), { name: 'Asha', password: '', role: 'admin', added_later: 'x' });
  assert.equal(drafts.restoredValue('', 'just text'), 'just text'); // a form whose value is one string
});

test('drafts: log out removes every draft in this browser and nothing else', () => {
  const s = fakeStore();
  drafts.writeDraft(s, drafts.draftKey(1, 'a'), { t: 1 }, 0);
  drafts.writeDraft(s, drafts.draftKey(2, 'b'), { t: 2 }, 0);
  s.setItem('kjs_nav_order', '[]');
  drafts.clearAllDrafts(s);
  // Only the time of the log out is added (so tabs still open keep no more drafts: drafts-safety.test.mjs)
  assert.deepEqual([...s.map.keys()].sort(), ['kjs_drafts_logged_out_at', 'kjs_nav_order']);
});

// ---------- Edge cases and things that must fail ----------

test('drafts: the same value typed again keeps its first time, so the 8 hours are not stretched by a restore', () => {
  const s = fakeStore();
  const key = drafts.draftKey(1, 'f');
  drafts.writeDraft(s, key, { a: 1 }, 0);
  drafts.writeDraft(s, key, { a: 1 }, 5 * HOUR);
  assert.equal(drafts.readDraft(s, key, 8, 9 * HOUR), null);
  drafts.writeDraft(s, key, { a: 2 }, 5 * HOUR); // a real change counts from now
  assert.deepEqual(drafts.readDraft(s, key, 8, 9 * HOUR), { a: 2 });
});

test('drafts: broken, hand-edited or future-dated drafts are thrown away, never shown', () => {
  const s = fakeStore();
  const key = drafts.draftKey(1, 'f');
  for (const bad of ['not json', '{"value":{"a":1}}', '{"at":"yesterday","value":1}', 'null', `{"at":${10 * HOUR},"value":1}`]) {
    s.setItem(key, bad);
    assert.equal(drafts.readDraft(s, key, 8, HOUR), null, bad);
    assert.equal(s.getItem(key), null, `${bad} left behind`);
  }
});

test('drafts: storage full or blocked never breaks the form', () => {
  const s = fakeStore();
  s.full = true;
  assert.doesNotThrow(() => drafts.writeDraft(s, 'k', { a: 1 }, 0));
  const blocked = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); }, removeItem() { throw new Error('blocked'); }, key() { throw new Error('blocked'); }, length: 1 };
  assert.equal(drafts.readDraft(blocked, 'k', 8, 0), null);
  assert.doesNotThrow(() => drafts.writeDraft(blocked, 'k', 1, 0));
  assert.doesNotThrow(() => drafts.removeDraft(blocked, 'k'));
  assert.doesNotThrow(() => drafts.clearAllDrafts(blocked));
});

test('drafts: short and joined secret names are caught too (pwd, mpin, cardNo, apiKey, aadhaar)', () => {
  for (const secret of ['pwd', 'newPwd', 'mpin', 'tpin', 'cardNo', 'card_num', 'apiKey', 'private_key', 'aadhaar', 'aadhar_number'])
    assert.equal(drafts.isSecretField(secret), true, secret);
  for (const fine of ['key', 'keyword', 'cardTitle', 'api', 'privateNote', 'number'])
    assert.equal(drafts.isSecretField(fine), false, fine);
});

test('drafts: opening the portal sweeps away anyone\'s drafts older than draft_hours (no log out needed)', () => {
  const s = fakeStore();
  drafts.writeDraft(s, drafts.draftKey(1, 'old'), { a: 1 }, 0);
  drafts.writeDraft(s, drafts.draftKey(2, 'fresh'), { a: 2 }, 7 * HOUR);
  s.setItem(drafts.draftKey(3, 'broken'), 'not json');
  s.setItem('kjs_nav_open', '{}');
  drafts.sweepOldDrafts(s, 8, 9 * HOUR);
  assert.deepEqual([...s.map.keys()].sort(), [drafts.draftKey(2, 'fresh'), 'kjs_nav_open'].sort());
});

// ---------- "Leave anyway?" (shared/lib/leave-guard.ts) ----------
const guard = await load('leave-guard');
const plain = { button: 0, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, defaultPrevented: false };
const link = (href, more = {}) => ({ href, target: '', download: false, ...more });
const HERE = 'https://twins.kjsindia.com/employee/leads?tab=new';

test('leave guard: asks only when a form has something unsaved, and only once on the way out', () => {
  const asked = [];
  const yes = (t) => (asked.push(t), true);
  assert.equal(guard.okToLeave(yes), true);
  assert.equal(asked.length, 0); // nothing typed: no question
  guard.setUnsaved('a', true);
  assert.equal(guard.okToLeave(() => false), false); // No: stay, still unsaved
  assert.equal(guard.hasUnsaved(), true);
  assert.equal(guard.okToLeave(yes), true);
  assert.deepEqual(asked, ['You have unsaved changes. Leave anyway?']);
  assert.equal(guard.okToLeave(yes), true); // Yes: the same move isn't asked again by the next check on the way
  assert.equal(asked.length, 1);
  guard.setUnsaved('a', false);
});

test('leave guard: after a Yes the form stays marked, so a form still on screen asks again next time', async () => {
  const asked = [];
  const yes = (t) => (asked.push(t), true);
  await new Promise((r) => setTimeout(r, 5)); // the move from the test above has gone
  guard.setUnsaved('f', true);
  assert.equal(guard.okToLeave(yes), true);
  await new Promise((r) => setTimeout(r, 5)); // the move has gone (a ?tab= link: the form is still there)
  assert.equal(guard.hasUnsaved(), true);
  assert.equal(guard.okToLeave(yes), true);
  assert.equal(asked.length, 2); // asked again
  await new Promise((r) => setTimeout(r, 5));
  guard.setUnsaved('f', false);
});

test('leave guard: a form that is sent or closed stops counting; two forms count apart', () => {
  guard.setUnsaved('a', true);
  guard.setUnsaved('b', true);
  guard.setUnsaved('a', false);
  assert.equal(guard.hasUnsaved(), true);
  guard.setUnsaved('b', false);
  assert.equal(guard.hasUnsaved(), false);
});

test('leave guard: a plain click to another page of the portal leaves it', () => {
  assert.equal(guard.leavesPage(plain, link('/employee/dashboard'), HERE), true);
  assert.equal(guard.leavesPage(plain, link('/employee/leads?tab=all'), HERE), true); // another tab of the page
});

// ---------- Edge cases and things that must fail ----------

test('leave guard: new tab, other site, download or the same page never ask', () => {
  for (const k of ['ctrlKey', 'metaKey', 'shiftKey', 'altKey']) assert.equal(guard.leavesPage({ ...plain, [k]: true }, link('/x'), HERE), false, k);
  assert.equal(guard.leavesPage({ ...plain, button: 1 }, link('/x'), HERE), false); // middle click
  assert.equal(guard.leavesPage({ ...plain, defaultPrevented: true }, link('/x'), HERE), false);
  assert.equal(guard.leavesPage(plain, link('/x', { target: '_blank' }), HERE), false);
  assert.equal(guard.leavesPage(plain, link('/files/a.pdf', { download: true }), HERE), false);
  assert.equal(guard.leavesPage(plain, link('https://wa.me/91000'), HERE), false);
  assert.equal(guard.leavesPage(plain, link('/employee/leads?tab=new#top'), HERE), false);
  assert.equal(guard.leavesPage(plain, link('http://['), HERE), false); // broken address: leave it to the browser
});

// ---------- plain forms: fields read from the page (drafts.ts readFields, used by useFormDraft) ----------
const field = (tagName, more = {}) => ({ tagName, type: tagName === 'INPUT' ? 'text' : undefined, name: '', id: '', value: '', ...more });

test('plain form drafts: text, select, textarea, ticks and radios are read by name (else id)', () => {
  const read = drafts.readFields([
    field('INPUT', { name: 'name', value: 'Asha' }),
    field('INPUT', { id: 'il-phone', type: 'tel', value: '98765' }), // the phone box's number: id only
    field('SELECT', { name: 'kind', value: 'call' }),
    field('TEXTAREA', { name: 'message', value: 'Needs samples' }),
    field('INPUT', { name: 'active', type: 'checkbox', checked: true, value: 'on' }),
    field('INPUT', { name: 'days', type: 'checkbox', checked: true, value: 'mon' }),
    field('INPUT', { name: 'days', type: 'checkbox', checked: false, value: 'tue' }),
    field('INPUT', { name: 'days', type: 'checkbox', checked: true, value: 'wed' }),
    field('INPUT', { name: 'size', type: 'radio', checked: false, value: 's' }),
    field('INPUT', { name: 'size', type: 'radio', checked: true, value: 'm' }),
    field('SELECT', { name: 'tags', multiple: true, value: 'a', selectedOptions: [{ value: 'a' }, { value: 'c' }] }),
  ]);
  assert.deepEqual(read, { name: 'Asha', 'il-phone': '98765', kind: 'call', message: 'Needs samples', active: true, days: ['mon', 'wed'], size: 'm', tags: ['a', 'c'] });
});

// ---------- Edge cases and things that must fail ----------

test('plain form drafts: passwords, files, hidden fields, buttons and secret names are never read', () => {
  const read = drafts.readFields([
    field('INPUT', { name: 'password', type: 'password', value: 'x' }),
    field('INPUT', { name: 'note', type: 'password', value: 'y' }), // a password box, whatever its name
    field('INPUT', { name: 'files', type: 'file', value: 'C:\\fakepath\\a.pdf' }),
    field('INPUT', { name: 'phone', type: 'hidden', value: '+91 98765' }),
    field('INPUT', { name: 'go', type: 'submit', value: 'Save' }),
    field('BUTTON', { name: 'b', value: 'x' }),
    field('INPUT', { name: 'otp', value: '123456' }),
    field('INPUT', { id: 'new-pin', value: '1234' }),
    field('INPUT', { value: 'no name, no id' }),
    field('FIELDSET', { name: 'group' }),
  ]);
  assert.deepEqual(read, {});
});

test('plain form drafts: a radio group with nothing picked reads as empty, so it compares equal to a fresh form', () => {
  const group = (picked) => ['a', 'b'].map((v) => field('INPUT', { name: 'r', type: 'radio', value: v, checked: v === picked }));
  assert.deepEqual(drafts.readFields(group(null)), { r: '' });
  assert.deepEqual(drafts.readFields(group('b')), { r: 'b' });
});
