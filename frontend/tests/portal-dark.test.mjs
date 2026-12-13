// Portal dark mode (config/portal.ini theme_toggle): every light background the portal uses must have a dark rule in
// src/app/globals.css, or that box stays white under text the dark map has made light (unreadable); and every dark
// custom text colour of the new look must have a light one.
//   npm test        (from frontend/)
// The scan covers the portal's code (features, portal shells, shared, admin and employee pages), and every form a
// class can take: opacity (bg-slate-50/60), a custom value (bg-[#fafbfc]), any prefix (hover:, newlook:, odd:,
// disabled:…) and gradient stops (from- / via- / to-).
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
const portalCode = () => DIRS.flatMap((d) => files(join(SRC, d))).map((f) => readFileSync(f, 'utf8')).join('\n');
const darkRules = () =>
  readFileSync(join(SRC, 'app', 'globals.css'), 'utf8').split('\n').filter((l) => l.startsWith('html.portal-dark')).join('\n');
const lum = (h) => {
  const n = h.length === 3 ? [...h].map((x) => parseInt(x + x, 16)) : [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  const [r, g, b] = n.map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
// The whole class, not a part of a longer one (.bg-slate-50 must not count .bg-slate-50\/60 as its rule)
const rx = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const hasRule = (css, c) => new RegExp(`${rx(`.${esc(c)}`)}(?=[\\s,):{])`).test(css);
const esc = (c) => c.replace(/([:/\[\]#.])/g, '\\$1');

// A whole class (with every prefix) that paints a light background: white, near-white custom values, the pale greys
// and tints (50 / 100 / 200), as a background or a gradient stop; a custom colour counts when it is near-white
const LIGHT = /(?<![\w:/\[-])((?:[\w-]+:)*(?:bg|from|via|to)-(?:white|paper|gold-light\/\d+|(?:slate|stone|gray|zinc|neutral|red|rose|pink|amber|orange|yellow|emerald|green|teal|lime|sky|blue|indigo|cyan|violet|purple|fuchsia)-(?:50|100|200)|\[#[0-9a-f]{3,6}\])(?:\/\d+)?)(?![\w/-])/gi;

test('every light background in the portal has a dark rule', () => {
  const dark = darkRules();
  const custom = (c) => c.match(/\[#([0-9a-f]{3,6})\]/i)?.[1];
  const used = new Set([...portalCode().matchAll(LIGHT)].map((m) => m[1]).filter((c) => !custom(c) || lum(custom(c)) > 0.8));
  // See-through white (bg-white/5, /10…) is a light film on the dark sidebar: right as it is. dark: is the
  // website's own dark mode, never on in the portal's colours.
  const missing = [...used].filter((c) => !/^(?:[\w-]+:)*bg-white\/[1-4]?\d$/.test(c) && !c.startsWith('dark:') && !hasRule(dark, c));
  assert.deepEqual(missing.sort(), [], `No dark rule in globals.css for: ${missing.join(', ')}`);
});

// Right as they are: website-only pages (the portal's dark mode never reaches them), a dark line drawn on a dark
// box (CategoryPicker) and the red label on the always-dark sidebar (SidebarNav)
const KEEP = new Set(['text-[#0f172a]', 'text-[#475569]', 'text-[#5b6b82]', 'text-[#92400e]', 'border-[#2a3850]', 'text-[#d93030]']);

test('every dark text or line colour in the portal has a light one in dark mode', () => {
  const dark = darkRules();
  const DARK = /(?<![\w:/\[-])((?:[\w-]+:)*(?:text|border)-(?:forest|ink|portal-navy|(?:slate|stone|gray|zinc|neutral)-(?:600|700|800|900|950)|(?:red|rose|pink|amber|orange|yellow|emerald|green|teal|lime|sky|blue|indigo|cyan|violet|purple|fuchsia)-(?:700|800|900|950)|\[#([0-9a-f]{3,6})\]))(?![\w/-])/gi;
  const used = new Set(
    [...portalCode().matchAll(DARK)].filter((m) => !m[2] || lum(m[2]) < 0.2).map((m) => m[1]).filter((c) => !c.startsWith('dark:') && !KEEP.has(c)),
  );
  const missing = [...used].filter((c) => !hasRule(dark, c));
  assert.deepEqual(missing.sort(), [], `No light colour in dark mode for: ${missing.join(', ')}`);
});

test('the dark rules only apply to the portal, with the dark choice', () => {
  const css = readFileSync(join(SRC, 'app', 'globals.css'), 'utf8');
  for (const l of css.split('\n').filter((x) => x.includes('portal-dark') && x.includes('{')))
    assert.ok(l.startsWith('html.portal-dark body:has(.portal-new, .portal-wait)'), `Not scoped to the portal: ${l.slice(0, 80)}`);
});
