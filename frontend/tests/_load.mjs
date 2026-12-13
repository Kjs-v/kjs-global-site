// The shared harness of the unit tests for small helpers (the .ts files under src/shared, src/shells and
// src/features), with Node's built-in test runner (no extra package):
//   npm test        (from frontend/; runs every tests/*.test.mjs, one process per file)
// Each TypeScript file is compiled on the fly with the project's own TypeScript, then imported.
// A helper is found by its file name wherever it lives under src/, so moving it to another folder needs no change here.
// SRC_DIR=<folder> runs the same tests on another copy of src/ (e.g. old code, to see them fail).
// Not a test file itself (no .test.mjs): each area file imports what it needs from here. Every file runs in its own
// process, so a file sets up any global it relies on (window, fetch, document) itself.
import { createHash } from 'node:crypto';
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import ts from 'typescript';

export const SRC = process.env.SRC_DIR || fileURLToPath(new URL('../src/', import.meta.url));

// Finds a helper under src/. `file` is a path ('shared/lib/api.ts') or just a file name ('safe-url.ts'). A bare name must
// match exactly one file; when two share a name (every feature has its own api.ts), the test gives the path.
const FOUND = readdirSync(SRC, { recursive: true }).map((p) => String(p).split('\\').join('/')).filter((p) => !p.includes('node_modules'));
export function srcFile(file) {
  const byName = () => FOUND.filter((p) => p.split('/').pop() === file.split('/').pop());
  // A path that isn't there (SRC_DIR = an older src/ with the old folders): fall back to the file name
  const hits = file.includes('/') && FOUND.includes(file) ? [file] : byName();
  if (hits.length !== 1) throw new Error(`${file}: expected one file under src/, found ${hits.length}${hits.length ? ` (${hits.join(', ')}): give the path` : ''}`);
  return join(SRC, hits[0]);
}
export const OUT = mkdtempSync(join(tmpdir(), 'kjs-lib-test-'));
process.on('exit', () => rmSync(OUT, { recursive: true, force: true }));
export const ORIGIN = 'http://localhost:3002';

/** Compiles src/.../<name>.ts (with its imports replaced by `stubs`) and returns the compiled file's URL. */
export function compile(name, stubs = '', before = '') {
  // Every import (one line or several) is removed; `stubs` (added after) and `before` (added first, for what
  // the file uses as soon as it loads) define what the file needs instead
  const source = before + '\n' + readFileSync(srcFile(`${name}.ts`), 'utf8').replace(/^import\b[\s\S]*?from\s*['"][^'"]+['"];?/gm, '') + '\n' + stubs;
  const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
  // The file name carries a hash of the code: Node keeps every imported file for the whole run, so the same name
  // loaded again with other stubs must be a new file, or it silently gets the first load's stubs
  const hash = createHash('sha256').update(js).digest('hex').slice(0, 12);
  const file = join(OUT, `${name.replaceAll("/", "__")}.${hash}.mjs`);
  writeFileSync(file, js);
  return pathToFileURL(file).href;
}

/** Compiles src/.../<name>.ts (with its imports replaced by `stubs`) and imports it. */
export async function load(name, stubs = '', before = '') {
  return import(compile(name, stubs, before));
}
