// The folder rules of the frontend (frontend/CLAUDE.md item 6), checked on every import under src/.
// Imports and exports are read with TypeScript's own parser (already a dev dependency; no extra package), so
// comments, multi-line lists, `type` markers and `default as` are read exactly as the compiler reads them.
//   npm test        (from frontend/)
// SRC_DIR=<folder> runs the same checks on another copy of src/.
//
// The rules:
//   1. Layers, one way only: app -> shells -> features -> shared. shared imports nothing above it; features never
//      import shells or app; shells never import app.
//   2. Outside a feature, import its front door (index.ts) or a public file: one the front door re-exports, and only
//      names it re-exports from that file (`export *` makes every named export public, never the default).
//   3. No loop between features (A uses B and B uses A), counting value imports only: types vanish at build.
//   4. A server file can't take a plain value (not a component) from another feature's browser file ('use client'),
//      through its front door or directly, named or default: on the server it would be a client reference.
//   5. A browser file imports the exact public file of another feature, not its front door, except for types: a
//      front door would ship the whole feature to the browser for one helper.
//   6. Inside a feature, its own files are imported by relative path ('./api'), not '@/features/<same>/...'.
// "Import" means every form: import/export ... from, side-effect `import 'x'`, dynamic `import('x')`,
// `import x = require('x')` and `require('x')`. Files scanned: .ts, .tsx, .js, .jsx, .mjs.
// Browser vs server is decided by a file's own 'use client' line (a helper without it counts as a server file).
import assert from 'node:assert/strict';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, posix } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';

const SRC = process.env.SRC_DIR || fileURLToPath(new URL('../src/', import.meta.url));
if (!existsSync(SRC)) throw new Error(`src folder not found: ${SRC} (check SRC_DIR)`);
const FILES = readdirSync(SRC, { recursive: true })
  .map((p) => String(p).split('\\').join('/'))
  .filter((p) => /\.(ts|tsx|js|jsx|mjs)$/.test(p) && !p.includes('node_modules'));
const text = new Map(FILES.map((p) => [p, readFileSync(join(SRC, p), 'utf8')]));
const asts = new Map();
const ast = (p) => {
  const kind = p.endsWith('.tsx') ? ts.ScriptKind.TSX : p.endsWith('.jsx') ? ts.ScriptKind.JSX : /\.m?js$/.test(p) ? ts.ScriptKind.JS : ts.ScriptKind.TS;
  if (!asts.has(p)) asts.set(p, ts.createSourceFile(p, text.get(p) || '', ts.ScriptTarget.Latest, true, kind));
  return asts.get(p);
};
const hasModifier = (n, kind) => (ts.canHaveModifiers(n) ? ts.getModifiers(n) : undefined)?.some((m) => m.kind === kind);

// 'use client' is a directive: the first statements may be string literals
function isClient(p) {
  if (!text.has(p)) return false;
  for (const st of ast(p).statements) {
    if (!ts.isExpressionStatement(st) || !ts.isStringLiteral(st.expression)) break;
    if (st.expression.text === 'use client') return true;
  }
  return false;
}
const layer = (p) => (p.startsWith('app/') ? 'app' : p.startsWith('shells/') ? 'shells' : p.startsWith('features/') ? 'features' : p.startsWith('shared/') ? 'shared' : 'other');
const featureOf = (p) => (p && p.startsWith('features/') ? p.split('/')[1] : null);
const RANK = { app: 3, shells: 2, features: 1, shared: 0 };

const resolve = (from, spec) => {
  const base = spec.startsWith('@/') ? spec.slice(2) : spec.startsWith('.') ? posix.normalize(posix.join(posix.dirname(from), spec)) : null;
  if (base === null) return null;
  for (const e of ['.ts', '.tsx', '.js', '.jsx', '.mjs', '/index.ts', '/index.tsx', '/index.js', '']) if (text.has(base + e)) return base + e;
  return base; // unresolved (CSS, a missing file): tsc catches a missing one
};

// Every import of a file: { spec, typeOnly, def, all, names: [{ name (source), local, type }] }
// all = the whole module is taken (side-effect import, dynamic import, `import * as`, `export * from`)
const importCache = new Map();
function imports(p) {
  if (importCache.has(p)) return importCache.get(p);
  const out = [];
  const visit = (n) => {
    if (ts.isImportDeclaration(n) && ts.isStringLiteral(n.moduleSpecifier)) {
      const c = n.importClause;
      const imp = { spec: n.moduleSpecifier.text, typeOnly: Boolean(c?.isTypeOnly), def: Boolean(c?.name), all: false, sideEffect: !c, names: [] };
      const b = c?.namedBindings;
      if (b && ts.isNamespaceImport(b)) imp.all = true;
      if (b && ts.isNamedImports(b)) for (const el of b.elements) {
        const name = (el.propertyName || el.name).text;
        if (name === 'default') { if (!el.isTypeOnly) imp.def = true; continue; }
        imp.names.push({ name, local: el.name.text, type: el.isTypeOnly });
      }
      out.push(imp);
    } else if (ts.isExportDeclaration(n) && n.moduleSpecifier && ts.isStringLiteral(n.moduleSpecifier)) {
      const imp = { spec: n.moduleSpecifier.text, typeOnly: n.isTypeOnly, def: false, all: !n.exportClause, names: [], reexport: true, ns: null };
      if (n.exportClause && ts.isNamedExports(n.exportClause)) for (const el of n.exportClause.elements) {
        const name = (el.propertyName || el.name).text;
        if (name === 'default') { if (!el.isTypeOnly) imp.def = true; imp.names.push({ name, local: el.name.text, type: el.isTypeOnly }); continue; }
        imp.names.push({ name, local: el.name.text, type: el.isTypeOnly });
      }
      if (n.exportClause && ts.isNamespaceExport(n.exportClause)) imp.ns = n.exportClause.name.text; // `export * as ns`
      out.push(imp);
    } else if (ts.isCallExpression(n) && n.expression.kind === ts.SyntaxKind.ImportKeyword && n.arguments[0] && ts.isStringLiteral(n.arguments[0])) {
      // Inside next/dynamic or React.lazy a dynamic import gives a component (its default); anywhere else
      // (`const { helper } = await import(...)`) it can take any value, so it counts as the whole module
      let up = n.parent;
      while (up && (ts.isArrowFunction(up) || ts.isParenthesizedExpression(up) || ts.isBlock(up) || ts.isReturnStatement(up) || ts.isPropertyAccessExpression(up) || ts.isCallExpression(up) && up.expression.getText().endsWith('.then'))) up = up.parent;
      const forComponent = up && ts.isCallExpression(up) && /(^|\.)(dynamic|lazy)$/.test(up.expression.getText());
      out.push({ spec: n.arguments[0].text, typeOnly: false, def: true, all: !forComponent, dynamic: true, names: [] });
    } else if (ts.isImportEqualsDeclaration(n) && ts.isExternalModuleReference(n.moduleReference) && ts.isStringLiteral(n.moduleReference.expression)) {
      out.push({ spec: n.moduleReference.expression.text, typeOnly: n.isTypeOnly, def: true, all: true, names: [] });
    } else if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === 'require' && n.arguments[0] && ts.isStringLiteral(n.arguments[0])) {
      out.push({ spec: n.arguments[0].text, typeOnly: false, def: true, all: true, names: [] });
    }
    ts.forEachChild(n, visit);
  };
  visit(ast(p));
  importCache.set(p, out);
  return out;
}
const valueNames = (imp) => (imp.typeOnly ? [] : imp.names.filter((n) => !n.type && n.name !== 'default'));
const takesValues = (imp) => !imp.typeOnly && (imp.def || imp.all || imp.sideEffect || valueNames(imp).length > 0);

// What a file exports itself: name -> { kind: 'component' | 'value', from?: [spec, name] } (types left out).
// A component is a capitalised function (declaration, arrow, function expression, or memo/forwardRef/dynamic/lazy
// of one) or a capitalised class that extends Component / PureComponent. Everything else (a context, a constant, a
// helper, an object) is a plain value. `default` is included when the file has a default export.
function isComponentInit(init) {
  if (!init) return false;
  if (ts.isArrowFunction(init) || ts.isFunctionExpression(init)) return true;
  if (ts.isCallExpression(init)) return /(^|\.)(memo|forwardRef|dynamic|lazy)$/.test(init.expression.getText());
  return false;
}
const isComponentClass = (c) => (c.heritageClauses || []).some((h) => h.types.some((t) => /(^|\.)(Pure)?Component$/.test(t.expression.getText())));
const bindingNames = (b) => (ts.isIdentifier(b) ? [b.text] : b.elements.flatMap((el) => (ts.isOmittedExpression(el) ? [] : bindingNames(el.name))));
const exportCache = new Map();
function ownExports(p) {
  if (exportCache.has(p)) return exportCache.get(p);
  const out = new Map();
  exportCache.set(p, out);
  if (!text.has(p)) return out;
  const sf = ast(p);
  const local = new Map(); // top-level names -> { kind, from? }
  for (const st of sf.statements) {
    if (ts.isFunctionDeclaration(st) && st.name) local.set(st.name.text, { kind: /^[A-Z]/.test(st.name.text) ? 'component' : 'value' });
    if (ts.isClassDeclaration(st) && st.name) local.set(st.name.text, { kind: /^[A-Z]/.test(st.name.text) && isComponentClass(st) ? 'component' : 'value' });
    if (ts.isEnumDeclaration(st)) local.set(st.name.text, { kind: 'value' });
    if (ts.isVariableStatement(st)) for (const d of st.declarationList.declarations) {
      if (ts.isIdentifier(d.name)) local.set(d.name.text, { kind: /^[A-Z]/.test(d.name.text) && isComponentInit(d.initializer) ? 'component' : 'value' });
      else for (const n of bindingNames(d.name)) local.set(n, { kind: 'value' }); // export const { a, b } = ...
    }
    if (ts.isImportDeclaration(st) && st.importClause && !st.importClause.isTypeOnly && ts.isStringLiteral(st.moduleSpecifier)) {
      const spec = st.moduleSpecifier.text, c = st.importClause;
      if (c.name) local.set(c.name.text, { kind: 'value', from: [spec, 'default'] });
      if (c.namedBindings && ts.isNamedImports(c.namedBindings)) for (const el of c.namedBindings.elements)
        if (!el.isTypeOnly) local.set(el.name.text, { kind: 'value', from: [spec, (el.propertyName || el.name).text] });
      if (c.namedBindings && ts.isNamespaceImport(c.namedBindings)) local.set(c.namedBindings.name.text, { kind: 'value', from: [spec, '*'] });
    }
  }
  for (const st of sf.statements) {
    const exported = hasModifier(st, ts.SyntaxKind.ExportKeyword);
    const isDefault = hasModifier(st, ts.SyntaxKind.DefaultKeyword);
    if (exported && (ts.isFunctionDeclaration(st) || ts.isClassDeclaration(st))) {
      const fnName = st.name?.text;
      const kind = ts.isFunctionDeclaration(st) ? (fnName ? (/^[A-Z]/.test(fnName) ? 'component' : 'value') : 'component') : (isComponentClass(st) ? 'component' : 'value');
      out.set(isDefault ? 'default' : st.name.text, { kind });
    }
    if (exported && ts.isEnumDeclaration(st)) out.set(st.name.text, { kind: 'value' });
    if (exported && ts.isVariableStatement(st)) for (const d of st.declarationList.declarations) for (const n of bindingNames(d.name)) out.set(n, local.get(n));
    if (ts.isExportAssignment(st) && !st.isExportEquals) {
      const e = st.expression;
      out.set('default', ts.isIdentifier(e) && local.has(e.text) ? local.get(e.text) : { kind: isComponentInit(e) || ts.isClassExpression(e) ? 'component' : 'value' });
    }
    if (ts.isExportDeclaration(st) && !st.moduleSpecifier && !st.isTypeOnly && st.exportClause && ts.isNamedExports(st.exportClause))
      for (const el of st.exportClause.elements) if (!el.isTypeOnly) out.set(el.name.text, local.get((el.propertyName || el.name).text) || { kind: 'value' });
  }
  return out;
}
// Where an exported name really comes from, following imports and re-exports: [file, name, kind] or null
function origin(p, name, seen = new Set()) {
  const key = p + '#' + name;
  if (seen.has(key) || !text.has(p)) return null;
  seen.add(key);
  const own = ownExports(p).get(name);
  if (own) {
    if (own.from) {
      const f = resolve(p, own.from[0]);
      if (own.from[1] === '*') return text.has(f) ? [f, name, 'value'] : null; // a namespace object is a value
      return f && text.has(f) ? origin(f, own.from[1], seen) : null;
    }
    return [p, name, own.kind];
  }
  for (const imp of imports(p)) {
    if (!imp.reexport || imp.typeOnly) continue;
    const f = resolve(p, imp.spec);
    if (!f) continue;
    if (imp.ns === name) return text.has(f) ? [f, name, 'value'] : null; // `export * as name`: a namespace object
    const named = imp.names.find((n) => n.local === name && !n.type);
    if (named) return origin(f, named.name, seen);
    if (imp.all && name !== 'default') { const r = origin(f, name, seen); if (r) return r; }
  }
  return null;
}
// All value names a module exports (own + re-exported), for `import * as` / `export *`
function allValueNames(p, seen = new Set()) {
  if (seen.has(p) || !text.has(p)) return [];
  seen.add(p);
  const names = [...ownExports(p).keys()].filter((n) => n !== 'default');
  for (const imp of imports(p)) {
    if (!imp.reexport || imp.typeOnly) continue;
    if (imp.ns) names.push(imp.ns);
    else if (imp.all) names.push(...allValueNames(resolve(p, imp.spec), seen));
    else names.push(...imp.names.filter((n) => !n.type && n.local !== 'default').map((n) => n.local));
  }
  return names;
}

// A feature's front door: file -> { all, def, names:Set(source names) } (type-only re-exports make nothing public)
const doors = new Map();
function door(feat) {
  if (doors.has(feat)) return doors.get(feat);
  const idx = `features/${feat}/index.ts`;
  const pub = new Map();
  if (text.has(idx)) for (const imp of imports(idx)) {
    if (!imp.reexport) continue;
    const f = resolve(idx, imp.spec);
    if (!f || !text.has(f)) continue;
    if (imp.typeOnly || imp.ns) continue; // type-only, or `export * as ns`: makes none of the file's names public
    if (!pub.has(f)) pub.set(f, { all: false, def: false, names: new Set() });
    const e = pub.get(f);
    if (imp.all) e.all = true;
    for (const n of imp.names) if (!n.type) (n.name === 'default' ? (e.def = true) : e.names.add(n.name));
  }
  // `import { a } from './a'; export { a };` in the front door makes ./a's `a` public too
  if (text.has(idx)) for (const [, own] of ownExports(idx)) {
    if (!own?.from || own.from[1] === '*') continue;
    const f = resolve(idx, own.from[0]);
    if (!f || !text.has(f)) continue;
    if (!pub.has(f)) pub.set(f, { all: false, def: false, names: new Set() });
    if (own.from[1] === 'default') pub.get(f).def = true; else pub.get(f).names.add(own.from[1]);
  }
  doors.set(feat, pub);
  return pub;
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
      const feat = featureOf(t);
      if (!feat || feat === mine || t === `features/${feat}/index.ts`) continue;
      const pub = door(feat).get(t);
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
      const feat = featureOf(resolve(p, imp.spec));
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

test("rule 4: server files don't take another feature's browser-only plain value", () => {
  const bad = [];
  const check = (p, from, name) => {
    const o = origin(from, name);
    if (o && isClient(o[0]) && o[2] !== 'component') bad.push(`${p}: ${name} comes from browser file ${o[0]}`);
  };
  for (const p of FILES) {
    if (isClient(p)) continue;
    for (const imp of imports(p)) {
      if (imp.typeOnly) continue;
      const t = resolve(p, imp.spec);
      const feat = featureOf(t);
      if (!feat || feat === featureOf(p) || !text.has(t)) continue;
      if (imp.sideEffect) continue; // takes no value
      if (imp.def || imp.all) check(p, t, 'default'); // `import * as X` carries X.default too
      if (imp.all) { for (const n of allValueNames(t)) check(p, t, n); continue; }
      for (const n of valueNames(imp)) check(p, t, n.name);
    }
  }
  assert.deepEqual([...new Set(bad)], []);
});

test('rule 5: browser files import exact files of other features, not front doors (types excepted)', () => {
  const bad = [];
  for (const p of FILES) {
    if (!isClient(p)) continue;
    for (const imp of imports(p)) {
      const t = resolve(p, imp.spec);
      const feat = featureOf(t);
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
