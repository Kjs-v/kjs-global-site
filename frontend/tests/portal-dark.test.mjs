// Portal dark mode (config/portal.ini theme_toggle): every light background class the portal uses must have a dark
// rule in src/app/globals.css, or that box stays white under text the dark map has made light (unreadable).
//   npm test        (from frontend/)
// The scan covers the portal's code (features, portal shells, shared, admin and employee pages), and every form a
// class can take: opacity (bg-slate-50/60), a custom value (bg-[#fafbfc]), hover: and newlook: prefixes.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const SRC = join(import.meta.dirname, '..', 'src');
const DIRS = ['features', 'shells/portal', 'shared', 'app/[locale]/(admin)', 'app/[locale]/(employee)'];

function files(dir) {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? files(p) : /\.(tsx?|jsx?)$/.test(n) ? [p] : [];
  });
}

// Light backgrounds: white and near-white custom values, the pale greys (50 / 100 / 200) and the pale tints
const LIGHT = /(?<![\w-])((?:newlook:|hover:|group-hover:)*bg-(?:white|paper|(?:slate|stone|gray|zinc|neutral|red|rose|pink|amber|orange|yellow|emerald|green|teal|lime|sky|blue|indigo|cyan|violet|purple|fuchsia)-(?:50|100|200)|\[#(?:fff|ffffff|f[a-f][0-9a-f]{4}|e[e-f][0-9a-f]{4})\])(?:\/\d+)?)(?![\w/-])/gi;

const esc = (c) => c.replace(/([:/\[\]#.])/g, '\\$1');

test('every light background in the portal has a dark rule', () => {
  const css = readFileSync(join(SRC, 'app', 'globals.css'), 'utf8');
  const dark = css.split('\n').filter((l) => l.startsWith('html.portal-dark')).join('\n');
  const used = new Set();
  for (const d of DIRS) for (const f of files(join(SRC, d))) for (const m of readFileSync(f, 'utf8').matchAll(LIGHT)) used.add(m[1]);
  // See-through white (bg-white/5, /10…) is a light film on the dark sidebar: right as it is
  const missing = [...used].filter((c) => !/^(?:[\w-]+:)*bg-white\/[1-4]?\d$/.test(c) && !dark.includes(`.${esc(c)}`));
  assert.deepEqual(missing.sort(), [], `No dark rule in globals.css for: ${missing.join(', ')}`);
});

test('the dark rules only apply to the portal, with the dark choice', () => {
  const css = readFileSync(join(SRC, 'app', 'globals.css'), 'utf8');
  for (const l of css.split('\n').filter((x) => x.includes('portal-dark') && x.includes('{')))
    assert.ok(l.startsWith('html.portal-dark body:has(.portal-new, .portal-wait)'), `Not scoped to the portal: ${l.slice(0, 80)}`);
});
