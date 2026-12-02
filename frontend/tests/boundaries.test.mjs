// The folder rules of the frontend (uiRestructUpdate.md section 3, frontend/CLAUDE.md item 6), checked on every
// import line under src/. No extra package: it reads the files as text.
//   npm test        (from frontend/)
// SRC_DIR=<folder> runs the same checks on another copy of src/.
//
// The rules:
//   1. Layers, one way only: app -> shells -> features -> shared. shared imports nothing above it; features never
//      import shells or app; shells never import app.
//   2. Outside a feature, import its front door (index.ts) or a public file: one the front door re-exports, and only
//      names it re-exports from that file.
//   3. No loop between features (A uses B and B uses A), counting real (value) imports only: types vanish at build.
//   4. A server file can't take a plain value (not a component) that a browser file ('use client') exports through a
//      front door: on the server it would be a client reference, not a function.
//   5. A browser file imports the exact public file of another feature, not its front door, except for types: a
//      front door would ship the whole feature to the browser for one helper.
//   6. Inside a feature, its own files are imported by relative path ('./api'), not '@/features/<same>/...'.
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, posix } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const SRC = process.env.SRC_DIR || fileURLToPath(new URL('../src/', import.meta.url));
const FILES = readdirSync(SRC, { recursive: true })
  .map((p) => String(p).split('\\').join('/'))
  .filter((p) => /\.(ts|tsx)$/.test(p) && !p.includes('node_modules'));
const text = new Map(FILES.map((p) => [p, readFileSync(join(SRC, p), 'utf8')]));
const isClient = (p) => /^\s*['"]use client['"]/.test(text.get(p));
const layer = (p) => (p.startsWith('app/') ? 'app' : p.startsWith('shells/') ? 'shells' : p.startsWith('features/') ? 'features' : p.startsWith('shared/') ? 'shared' : 'other');
const featureOf = (p) => (p.startsWith('features/') ? p.split('/')[1] : null);
const RANK = { app: 3, shells: 2, features: 1, shared: 0 };

// Every import statement (static and `export ... from`) with what it names
function imports(p) {
  const out = [];
  // An import clause never holds ';' or quotes, so a match can't run on from code (e.g. `export default function`)
  const rx = /(?:^|\n)\s*(import|export)\s+(type\s+)?([^;'"]*?)\s*from\s*['"]([^'"]+)['"]/g;
  for (const m of text.get(p).matchAll(rx)) {
    const [, kind, typeOnly, what, spec] = m;
    const braces = what.match(/\{([^}]*)\}/);
    const names = braces ? braces[1].split(',').map((x) => x.trim()).filter(Boolean) : [];
    const def = /^\s*[A-Za-z_$][\w$]*\s*(,|$)/.test(what) && !what.trim().startsWith('*') && kind === 'import';
    out.push({ spec, typeOnly: Boolean(typeOnly), names, def, star: what.includes('*'), kind });
  }
  return out;
}
const resolve = (from, spec) => {
  const base = spec.startsWith('@/') ? spec.slice(2) : spec.startsWith('.') ? posix.normalize(posix.join(posix.dirname(from), spec)) : null;
  if (base === null) return null;
  for (const e of ['.ts', '.tsx', '/index.ts', '/index.tsx', '']) if (text.has(base + e)) return base + e;
  return base; // unresolved: other tests (tsc) catch it
};
const valueNames = (imp) => (imp.typeOnly ? [] : imp.names.filter((n) => !n.startsWith('type ')).map((n) => n.split(/\s+as\s+/)[0].trim()));

// A feature's front door: file -> what it makes public ('*', 'default', 'types', or names)
const doors = new Map();
function door(feat) {
  if (doors.has(feat)) return doors.get(feat);
  const p = `features/${feat}/index.ts`;
  const pub = new Map();
  for (const line of (text.get(p) || '').split('\n')) {
    let m;
    const add = (f, v) => { const k = posix.join(`features/${feat}`, f); const key = [...['.ts', '.tsx']].map((e) => k + e).find((x) => text.has(x)) || k; if (!pub.has(key)) pub.set(key, new Set()); pub.get(key).add(v); };
    if ((m = line.match(/^export \* from '\.\/(.+)';/))) add(m[1], '*');
    else if ((m = line.match(/^export type \* from '\.\/(.+)';/))) add(m[1], 'types');
    else if ((m = line.match(/^export \{ default as \w+ \} from '\.\/(.+)';/))) add(m[1], 'default');
    else if ((m = line.match(/^export \{ ([^}]+) \} from '\.\/(.+)';/))) for (const n of m[1].split(',')) add(m[2], n.trim());
  }
  doors.set(feat, pub);
  return pub;
}
// Exported names of a file: plain values (functions, consts, classes) vs components (capitalised)
const exportedValues = (p) => [...text.get(p).matchAll(/^export (?:async )?(?:function|const|let|class) (\w+)/gm)].map((m) => m[1]);

test('every feature has a front door (index.ts)', () => {
  const feats = [...new Set(FILES.map(featureOf).filter(Boolean))];
  assert.ok(feats.length > 0, 'no feature folders found');
  const missing = feats.filter((f) => !text.has(`features/${f}/index.ts`));
  assert.deepEqual(missing, [], `features without index.ts: ${missing.join(', ')}`);
});

test('rule 1: layers point one way (app -> shells -> features -> shared)', () => {
  const bad = [];
  for (const p of FILES) {
    const from = layer(p);
    if (!(from in RANK)) continue;
    for (const imp of imports(p)) {
      const t = resolve(p, imp.spec);
      if (!t) continue;
      const to = layer(t);
      if (to in RANK && RANK[to] > RANK[from]) bad.push(`${p} (${from}) imports ${imp.spec} (${to})`);
    }
  }
  assert.deepEqual(bad, []);
});

test('rule 2: outside a feature, only its front door or public files and names', () => {
  const bad = [];
  for (const p of FILES) {
    const mine = featureOf(p);
    for (const imp of imports(p)) {
      const t = resolve(p, imp.spec);
      const feat = t && featureOf(t);
      if (!feat || feat === mine || t === `features/${feat}/index.ts`) continue;
      const pub = door(feat).get(t);
      if (!pub) { bad.push(`${p}: ${t} is private (not in features/${feat}/index.ts)`); continue; }
      if (pub.has('*')) continue;
      if (imp.def && !pub.has('default')) bad.push(`${p}: default of ${t} is not public`);
      for (const n of valueNames(imp)) if (!pub.has(n)) bad.push(`${p}: ${n} from ${t} is not public`);
    }
  }
  assert.deepEqual(bad, []);
});

test('rule 3: no loop between features (value imports)', () => {
  const edges = new Map();
  for (const p of FILES) {
    const mine = featureOf(p);
    if (!mine) continue;
    for (const imp of imports(p)) {
      const t = resolve(p, imp.spec);
      const feat = t && featureOf(t);
      if (!feat || feat === mine || imp.typeOnly) continue;
      if (!imp.def && !imp.star && valueNames(imp).length === 0) continue; // types only
      if (!edges.has(mine)) edges.set(mine, new Set());
      edges.get(mine).add(feat);
    }
  }
  const loops = [];
  const walk = (n, path) => {
    for (const next of edges.get(n) || []) {
      if (path.includes(next)) loops.push([...path.slice(path.indexOf(next)), next].join(' -> '));
      else walk(next, [...path, next]);
    }
  };
  for (const n of edges.keys()) walk(n, [n]);
  assert.deepEqual([...new Set(loops)], []);
});

test("rule 4: server files don't take a browser file's plain value through a front door", () => {
  const bad = [];
  for (const p of FILES) {
    if (isClient(p)) continue;
    for (const imp of imports(p)) {
      const t = resolve(p, imp.spec);
      const feat = t && featureOf(t);
      if (!feat || feat === featureOf(p) || t !== `features/${feat}/index.ts`) continue;
      for (const n of valueNames(imp)) {
        if (/^[A-Z]/.test(n)) continue; // a component (or a provider): fine on the server
        for (const [file] of door(feat)) {
          if (isClient(file) && exportedValues(file).includes(n)) bad.push(`${p}: ${n} comes from browser file ${file}`);
        }
      }
    }
  }
  assert.deepEqual(bad, []);
});

test('rule 5: browser files import exact files of other features, not front doors (types excepted)', () => {
  const bad = [];
  for (const p of FILES) {
    if (!isClient(p)) continue;
    for (const imp of imports(p)) {
      const t = resolve(p, imp.spec);
      const feat = t && featureOf(t);
      if (!feat || feat === featureOf(p) || t !== `features/${feat}/index.ts`) continue;
      if (imp.def || valueNames(imp).length) bad.push(`${p}: ${imp.spec} (use the exact file)`);
    }
  }
  assert.deepEqual(bad, []);
});

test('rule 6: inside a feature, its own files by relative path', () => {
  const bad = [];
  for (const p of FILES) {
    const mine = featureOf(p);
    if (!mine) continue;
    for (const imp of imports(p)) if (imp.spec.startsWith(`@/features/${mine}/`) || imp.spec === `@/features/${mine}`) bad.push(`${p}: ${imp.spec}`);
  }
  assert.deepEqual(bad, []);
});

test('the old folders (src/lib, src/components) stay empty', () => {
  const old = FILES.filter((p) => p.startsWith('lib/') || p.startsWith('components/'));
  assert.deepEqual(old, [], 'new code goes in features/, shells/ or shared/');
  assert.ok(existsSync(SRC), 'src folder');
});
