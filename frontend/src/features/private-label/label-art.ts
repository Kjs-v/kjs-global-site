// Private label: the label in the 3D demo, drawn on a canvas (the same drawing is the still image without WebGL).
// The rules are pure (tests/lib.test.mjs checks them); drawLabel only paints.

export const LABEL_COLORS = [
  { name: 'Coffee brown', bg: '#4a2c1f', ink: '#f7e7c6' },
  { name: 'Forest green', bg: '#1f4a35', ink: '#f2f0e4' },
  { name: 'Royal blue', bg: '#1f3a6e', ink: '#f4f1e8' },
  { name: 'Crimson', bg: '#8c1c2b', ink: '#fdf2e0' },
  { name: 'Ivory', bg: '#f3ead4', ink: '#2b2117' },
] as const;

export const SHAPES = ['jar', 'tin', 'pouch'] as const;
export type Shape = (typeof SHAPES)[number];

/** The longest brand name the label shows (more would not fit at a readable size) */
export const BRAND_MAX = 22;

/** The characters of `s` as a person sees them: a flag or a joined emoji (family, skin tone) is one, not several
 *  code points (Intl.Segmenter; an older browser without it counts code points). */
export function characters(s: string): string[] {
  const Seg = (Intl as { Segmenter?: typeof Intl.Segmenter }).Segmenter;
  return Seg ? [...new Seg(undefined, { granularity: 'grapheme' }).segment(s)].map((x) => x.segment) : [...s];
}

/** What the visitor typed, cleaned: control characters (line breaks, tabs) become spaces; invisible format
 *  characters (zero-width spaces, direction overrides, a byte-order mark) go, except the joiner inside an emoji
 *  (family, profession); then spaces are squeezed and trimmed ("Line\nbreak" stays two words, no double space). */
const KEEP_OR_DROP = new RegExp([
  '((?<=\\p{Extended_Pictographic}\\p{M}*)\\u200d(?=\\p{Extended_Pictographic})', // emoji joiner
  '|(?<=\\p{L}\\p{M}*)[\\u200c\\u200d](?=\\p{L})', // between letters
  '|(?<=\\u{1F3F4}[\\u{E0020}-\\u{E007F}]*)[\\u{E0020}-\\u{E007F}])', // a subdivision flag's tags
  '|\\p{Cf}', // any other invisible format character
].join(''), 'gu');

function cleaned(input: unknown): string {
  if (typeof input !== 'string') return '';
  return input
    .replace(/\p{Cc}/gu, ' ')
    // Kept: a joiner (ZWJ) inside an emoji; ZWJ / ZWNJ between letters (Hindi, Telugu, Malayalam half-forms and
    // conjuncts depend on them); the tag characters of a subdivision flag (England, Scotland, Wales: 🏴 + tags)
    .replace(KEEP_OR_DROP, (m, keep) => (keep ? m : ''))
    .replace(/\s+/g, ' ')
    .trim();
}

/** The brand name as the label shows it: cleaned, at most BRAND_MAX characters (cut between characters, never inside
 *  a flag or an emoji). Empty → "Your Brand". */
export function brandText(input: unknown): string {
  const chars = characters(cleaned(input));
  return chars.length ? chars.slice(0, BRAND_MAX).join('').trim() : 'Your Brand';
}

/** The colour by name; unknown → the first. */
export const colorOf = (name: unknown) => LABEL_COLORS.find((c) => c.name === name) ?? LABEL_COLORS[0];

/** The font size that fits `text` in `width` (a rough width per character), between 40 and 120 px. */
export function fitSize(text: string, width: number): number {
  const per = 0.62; // average character width as a share of the font size (bold sans)
  return Math.max(40, Math.min(120, Math.floor(width / Math.max(1, characters(text).length) / per)));
}

/** The longest brand name the enquiry carries (the label shows BRAND_MAX of it; sales get what was typed) */
export const IDEA_BRAND_MAX = 100;

/** The visitor's idea for the enquiry: "Private label idea: brand "Kopi", Forest green label, jar." The brand name in
 *  full as typed (cleaned), never the label's shortened one; nothing typed → "no brand name yet", never "Your Brand". */
export function ideaMessage(brand: unknown, color: unknown, shape: unknown): string {
  const s = SHAPES.includes(shape as Shape) ? (shape as Shape) : 'jar';
  const typed = characters(cleaned(brand)).slice(0, IDEA_BRAND_MAX).join('').trim();
  // A " in the name becomes ” so the message stays one clear sentence for sales
  return `Private label idea: ${typed ? `brand "${typed.replaceAll('"', '”')}"` : 'no brand name yet'}, ${colorOf(color).name} label, ${s}.`;
}

/** `wrap`: the label round a jar or tin (1024 × 512, the name kept to the front); `face`: one face of a pouch
 *  (512 × 664, the name across most of it). */
export type LabelLayout = 'wrap' | 'face';

/** The font size at which `text` fits `maxWidth`: from the estimate down, measured, never below 14 px. */
function fittedFont(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): number {
  let size = fitSize(text, maxWidth);
  ctx.font = `800 ${size}px system-ui, sans-serif`;
  while (size > 14 && ctx.measureText(text).width > maxWidth) {
    size -= 2;
    ctx.font = `800 ${size}px system-ui, sans-serif`;
  }
  return size;
}

/** Paints the label for the brand and colour, on the canvas's own size. */
export function drawLabel(ctx: CanvasRenderingContext2D, brand: string, color: (typeof LABEL_COLORS)[number], product: string, layout: LabelLayout = 'wrap') {
  const { width: w, height: h } = ctx.canvas;
  ctx.fillStyle = color.bg;
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = color.ink;
  ctx.globalAlpha = 0.35;
  ctx.lineWidth = 6;
  ctx.strokeRect(24, 24, w - 48, h - 48);
  ctx.globalAlpha = 1;
  ctx.fillStyle = color.ink;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  // Round a jar or tin the name keeps to the middle 2/9 (about 80 degrees, the front when the pack faces you); on a
  // pouch face it may use most of the width. Measured: a long name gets a smaller font, never spills round the back.
  const text = brandText(brand);
  const front = layout === 'wrap' ? w / 4.5 : w * 0.82;
  fittedFont(ctx, text, front);
  // maxWidth too: a name still too wide at the smallest font is squeezed into the front, never round the back
  ctx.fillText(text, w / 2, h * 0.45, front);
  ctx.font = `600 ${layout === 'wrap' ? 34 : 30}px system-ui, sans-serif`;
  ctx.fillText(product, w / 2, h * 0.68, front * (layout === 'wrap' ? 1.6 : 1));
  ctx.font = '500 22px system-ui, sans-serif';
  ctx.globalAlpha = 0.7;
  ctx.fillText('Made by KJS India · Hyderabad', w / 2, h * 0.84, front * (layout === 'wrap' ? 1.6 : 1));
  ctx.globalAlpha = 1;
}
