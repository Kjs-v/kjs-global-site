// The folder rules of the frontend (frontend/CLAUDE.md item 6), checked on every import under src/.
// No extra package: it reads the files as text.
//   npm test        (from frontend/)
// SRC_DIR=<folder> runs the same checks on another copy of src/.
//
// The rules:
//   1. Layers, one way only: app -> shells -> features -> shared. shared imports nothing above it; features never
//      import shells or app; shells never import app.
//   2. Outside a feature, import its front door (index.ts) or a public file: one the front door re-exports, and only
//      names it re-exports from that file (`export *` makes every named export public, never the default).
//   3. No loop between features (A uses B and B uses A), counting real (value) imports only: types vanish at build.
//   4. A server file can't take a plain value (not a component) that a browser file ('use client') exports through a
//      front door: on the server it would be a client reference, not a value.
//   5. A browser file imports the exact public file of another feature, not its front door, except for types: a
//      front door would ship the whole feature to the browser for one helper.
//   6. Inside a feature, its own files are imported by relative path ('./api'), not '@/features/<same>/...'.
// "Import" means every form: import/export ... from, side-effect `import 'x'`, and dynamic `import('x')`.
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, posix } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

const SRC = process.env.SRC_DIR || fileURLToPath(new URL('../src/', import.meta.url));
if (!existsSync(SRC)) throw new Error(`src folder not found: ${SRC} (check SRC_DIR)`);
const FILES = readdirSync(SRC, { recursive: true })
  .map((p) => String(p).split('\\').join('/'))
  .filter((p) => /\.(ts|tsx)$/.test(p) && !p.includes('node_modules'));
const text = new Map(FILES.map((p) => [p, readFileSync(join(SRC, p), 'utf8')]));

// 'use client' must be the first statement; comments may come before it
const withoutLeadingComments = (s) => s.replace(/^(?:\s+|\/\/[^\n]*\n?|\/\*[\s\S]*?\*\/)*/, '');
const isClient = (p) => /^['"]use client['"]/.test(withoutLeadingComments(text.get(p)));
const layer = (p) => (p.startsWith('app/') ? 'app' : p.startsWith('shells/') ? 'shells' : p.startsWith('features/') ? 'features' : p.startsWith('shared/') ? 'shared' : 'other');
const featureOf = (p) => (p.startsWith('features/') ? p.split('/')[1] : null);
const RANK = { app: 3, shells: 2, features: 1, shared: 0 };
// A component (or provider) name: PascalCase with a lower-case letter. MAX_EXTRA and PRINT are plain values.
const isComponentName = (n) => /^[A-Z]/.test(n) && /[a-z]/.test(n) && !n.includes('_');

// Every import of a file: { spec, typeOnly, names: [{ name (source), local }], def, star, all }
// all = the whole module is taken (side-effect import, dynamic import, `import * as`, `export * from`)
function imports(p) {
  const s = text.get(p);
  const out = [];
  // An import clause never holds ';' or quotes, so a match can't run on from code
  const rx = /(?:^|\n|;)\s*(import|export)\s+(type\s+)?([^;'"]*?)\s*from\s*['"]([^'"]+)['"]/g;
  for (const m of s.matchAll(rx)) {
    const [, kind, typeOnly, what, spec] = m;
    const braces = what.match(/\{([^}]*)\}/);
    const names = (braces ? braces[1].split(',').map((x) => x.trim()).filter(Boolean) : []).map((x) => {
      const t = x.startsWith('type ');
      const [name, local] = x.replace(/^type\s+/, '').split(/\s+as\s+/).map((y) => y.trim());
      return { name, local: local || name, type: t };
    });
    const before = what.replace(/\{[^}]*\}/, '').replace(/,/g, ' ').trim();
    const star = /\*/.test(before);
    const def = kind === 'import' && !star && /^[A-Za-z_$][\w$]*$/.test(before.split(/\s+/)[0] || '') && before !== '';
    out.push({ spec, typeOnly: Boolean(typeOnly), names, def, star, all: star });
  }
  for (const m of s.matchAll(/(?:^|\n|;)\s*import\s*['"]([^'"]+)['"]/g)) out.push({ spec: m[1], typeOnly: false, names: [], def: false, star: false, all: true });
  for (const m of s.matchAll(/\bimport\(\s*['"]([^'"]+)['"]\s*\)/g)) out.push({ spec: m[1], typeOnly: false, names: [], def: false, star: false, all: true });
  return out;
}
const resolve = (from, spec) => {
  const base = spec.startsWith('@/') ? spec.slice(2) : spec.startsWith('.') ? posix.normalize(posix.join(posix.dirname(from), spec)) : null;
  if (base === null) return null;
  for (const e of ['.ts', '.tsx', '/index.ts', '/index.tsx', '']) if (text.has(base + e)) return base + e;
  return base; // unresolved: tsc catches it
};
const valueNames = (imp) => (imp.typeOnly ? [] : imp.names.filter((n) => !n.type));
const takesValues = (imp) => !imp.typeOnly && (imp.def || imp.all || valueNames(imp).length > 0);

// Names a file exports: values (function/const/let/class, `export { a, b as c }` lists) and whether it has a default
function exportsOf(p) {
  const s = text.get(p) || '';
  const values = new Set([...s.matchAll(/^export\s+(?:declare\s+)?(?:async\s+)?(?:function\*?|const|let|var|class|enum)\s+(\w+)/gm)].map((m) => m[1]));
  for (const m of s.matchAll(/(?:^|\n)\s*export\s+\{([^}]*)\}\s*(?!\s*from)(?=;|\n|$)/g))
    for (const x of m[1].split(',')) { const t = x.trim(); if (t && !t.startsWith('type ')) values.add(t.split(/\s+as\s+/).pop().trim()); }
  return { values, def: /(?:^|\n)\s*export\s+default\b/.test(s) };
}

// A feature's front door. pub: file -> { all, def, types, names:Set(source names) }; byName: public name -> [file, source]
const doors = new Map();
function door(feat) {
  if (doors.has(feat)) return doors.get(feat);
  const idx = `features/${feat}/index.ts`;
  const pub = new Map(), byName = new Map();
  const entry = (f) => { if (!pub.has(f)) pub.set(f, { all: false, def: false, types: false, names: new Set() }); return pub.get(f); };
  if (text.has(idx)) for (const imp of imports(idx)) {
    const f = resolve(idx, imp.spec);
    if (!f) continue;
    const e = entry(f);
    if (imp.typeOnly && imp.all) { e.types = true; continue; }
    if (imp.all) { e.all = true; for (const v of exportsOf(f).values) byName.set(v, [f, v]); continue; }
    for (const n of imp.names) {
      if (n.name === 'default') { e.def = true; byName.set(n.local, [f, 'default']); }
      else if (!n.type) { e.names.add(n.name); byName.set(n.local, [f, n.name]); }
    }
  }
  const d = { pub, byName };
  doors.set(feat, d);
  return d;
}

test('every feature has a front door (index.ts)', () => {
  const feats = [...new Set(FILES.map(featureOf).filter(Boolean))];
  assert.ok(feats.length > 0, 'no feature folders found');
  assert.deepEqual(feats.filter((f) => !text.has(`features/${f}/index.ts`)), [], 'features without index.ts');
});

test('rule 1: layers point one way (app -> shells -> features -> shared)', () => {
  const bad = [];
  for (const p of FILES) {
    const from = layer(p);
    if (!(from in RANK)) continue;
    for (const imp of imports(p)) {
      const to = layer(resolve(p, imp.spec) || '');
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
      const pub = door(feat).pub.get(t);
      if (!pub) { bad.push(`${p}: ${t} is private (not in features/${feat}/index.ts)`); continue; }
      if (imp.typeOnly) continue;
      if (imp.def && !pub.def) bad.push(`${p}: the default of ${t} is not public`);
      if (imp.all && !pub.all) bad.push(`${p}: takes all of ${t}, which is only partly public`);
      if (!pub.all) for (const n of valueNames(imp)) if (!pub.names.has(n.name)) bad.push(`${p}: ${n.name} from ${t} is not public`);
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
      const feat = featureOf(resolve(p, imp.spec) || '');
      if (!feat || feat === mine || !takesValues(imp)) continue;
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
      if (!feat || feat === featureOf(p) || t !== `features/${feat}/index.ts` || imp.typeOnly) continue;
      const { byName, pub } = door(feat);
      if (imp.all) {
        for (const [f, e] of pub) if (isClient(f) && (e.all || e.names.size)) bad.push(`${p}: takes all of ${imp.spec}, which includes browser file ${f}`);
        continue;
      }
      for (const n of valueNames(imp)) {
        const src = byName.get(n.name);
        if (!src) continue; // not a value of the front door (tsc catches a wrong name)
        const [f, name] = src;
        if (isClient(f) && name !== 'default' && !isComponentName(name)) bad.push(`${p}: ${n.name} comes from browser file ${f}`);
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
      if (feat && feat !== featureOf(p) && t === `features/${feat}/index.ts` && takesValues(imp)) bad.push(`${p}: ${imp.spec} (use the exact file)`);
    }
  }
  assert.deepEqual(bad, []);
});

test('rule 6: inside a feature, its own files by relative path', () => {
  const bad = [];
  for (const p of FILES) {
    const mine = featureOf(p);
    if (!mine) continue;
    for (const imp of imports(p)) if (imp.spec === `@/features/${mine}` || imp.spec.startsWith(`@/features/${mine}/`)) bad.push(`${p}: ${imp.spec}`);
  }
  assert.deepEqual(bad, []);
});

test('the old folders (src/lib, src/components) stay empty', () => {
  assert.deepEqual(FILES.filter((p) => p.startsWith('lib/') || p.startsWith('components/')), [], 'new code goes in features/, shells/ or shared/');
});
