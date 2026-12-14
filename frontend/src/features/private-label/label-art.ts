// Private label: the labels of the 3D demo (the catalogue design, 7 Dec 2026), drawn on canvases that wrap the packs.
// Three packs (stick pack, jar, tin), three steps (plain pack, label space, your brand). The same drawing is the
// still picture without WebGL. The rules are pure (tests/site-pages.test.mjs checks them); the draw* functions only paint.

/** The six label colours of the design. ink/accent are worked out from how light the colour is (labelInk). */
export const LABEL_COLORS = [
  { name: 'Navy', bg: '#16213a' },
  { name: 'Maroon', bg: '#7a1f2b' },
  { name: 'Green', bg: '#0f5c4a' },
  { name: 'Gold', bg: '#f4b952' },
  { name: 'Brown', bg: '#5b3420' },
  { name: 'Cream', bg: '#f6f1e7' },
] as const;
export type LabelColor = (typeof LABEL_COLORS)[number];

export const SHAPES = ['stick', 'jar', 'tin'] as const;
export type Shape = (typeof SHAPES)[number];

/** The packs as the side panel names and explains them (the design's words). */
export const PACK_INFO: Record<Shape, { name: string; where: string }> = {
  stick: { name: 'Stick pack', where: 'The film is printed with your design before the stick is made, so your brand can cover the whole front and back.' },
  jar: { name: 'Jar', where: 'Your label wraps around the body of the jar. The lid and the clear band above it stay free, so the product can be seen.' },
  tin: { name: 'Tin', where: 'Your design covers the full body of the tin, between the gold top and bottom rims. The press-in lid stays plain gold.' },
};

/** The products to show on the label, and the colour of the powder seen through the jar. */
export const LABEL_PRODUCTS = [
  { name: 'Instant Coffee', powder: '#4a2a17' },
  { name: '3-in-1 Coffee', powder: '#b98f66' },
  { name: 'Hot Chocolate', powder: '#5a3220' },
  { name: 'Mango Drink', powder: '#f0a63a' },
] as const;
export const productOf = (name: unknown) => LABEL_PRODUCTS.find((p) => p.name === name) ?? LABEL_PRODUCTS[0];

/** The three steps of the demo. */
export const STEPS = ['Plain pack', 'Label space', 'Your brand'] as const;

/** The longest brand name the label shows (the design's box takes 18; more would not fit at a readable size) */
export const BRAND_MAX = 18;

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

/** How light a colour is, 0 (black) to 1 (white). */
export function lightness(hex: string): number {
  const n = parseInt(hex.slice(1), 16);
  return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
}

/** The text and accent colours on a label colour: dark on a light label, light on a dark one. */
export function labelInk(bg: string): { ink: string; accent: string } {
  return lightness(bg) > 0.55 ? { ink: '#16213a', accent: '#92400e' } : { ink: '#ffffff', accent: '#f4b952' };
}

/** The longest brand name the enquiry carries (the label shows BRAND_MAX of it; sales get what was typed) */
export const IDEA_BRAND_MAX = 100;

/** The visitor's idea for the enquiry: "Private label idea: brand "Kopi", Green label, tin, Instant Coffee." The brand
 *  in full as typed (cleaned), never the label's shortened one; nothing typed → "no brand name yet", never "Your Brand". */
export function ideaMessage(brand: unknown, color: unknown, shape: unknown, product?: unknown): string {
  const s = SHAPES.includes(shape as Shape) ? PACK_INFO[shape as Shape].name.toLowerCase() : 'jar';
  const typed = characters(cleaned(brand)).slice(0, IDEA_BRAND_MAX).join('').trim();
  // A " in the name becomes ” so the message stays one clear sentence for sales
  return `Private label idea: ${typed ? `brand "${typed.replaceAll('"', '”')}"` : 'no brand name yet'}, ${colorOf(color).name} label, ${s}, ${productOf(product).name}.`;
}

/** What the drawings need: the brand, product, label colour, the visitor's logo (or none) and the site's fonts. */
export type LabelArt = { brand: string; product: string; color: string; logo: CanvasImageSource | null; logoW?: number; logoH?: number; display: string; body: string };

type Ctx = CanvasRenderingContext2D;

/** Sets the largest font (from `size` down, 2 px at a time, never below 10) at which `text` fits `width`. */
function fit(g: Ctx, text: string, width: number, size: number, weight: string, family: string) {
  do { g.font = `${weight} ${size}px ${family}`; size -= 2; } while (g.measureText(text).width > width && size > 10);
}

/** The brand mark: the visitor's logo, or the brand's first letter in a ring. */
function mark(g: Ctx, a: LabelArt, x: number, y: number, r: number, ink: string, accent: string) {
  if (a.logo) {
    const lw = a.logoW || 300, lh = a.logoH || 300, k = Math.min((r * 2.3) / lw, (r * 2) / lh);
    g.drawImage(a.logo, x - (lw * k) / 2, y - (lh * k) / 2, lw * k, lh * k);
    return;
  }
  g.lineWidth = r * 0.09; g.strokeStyle = accent; g.beginPath(); g.arc(x, y, r, 0, 7); g.stroke();
  g.fillStyle = ink; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `800 ${r * 1.1}px ${a.display}`;
  g.fillText((brandText(a.brand)[0] || 'B').toUpperCase(), x, y + r * 0.06);
}

/** The back of a pack: the usual details and a barcode, so "Show the back" shows a real-looking back. */
function details(g: Ctx, a: LabelArt, x: number, y: number, w: number, ink: string, lh: number) {
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = ink; g.font = `600 ${lh * 0.62}px ${a.body}`;
  ['Ingredients', 'Net weight', 'Batch and best before', 'Maker and licence no.'].forEach((t, i) => g.fillText(t, x, y + i * lh));
  const bw = Math.min(w * 0.62, lh * 4.2), bh = lh * 1.6, by = y + lh * 3.9;
  g.fillStyle = '#fff'; g.fillRect(x - bw / 2 - 8, by - 8, bw + 16, bh + 16); g.fillStyle = '#111';
  for (let i = 0, p = 0; p < bw - 4; i++) { const s = 2 + ((i * 7) % 5), q = 2 + ((i * 5) % 4); g.fillRect(x - bw / 2 + p, by, s, bh); p += s + q; }
}

/** Step 2: the space the label takes, dashed. */
function dash(g: Ctx, x: number, y: number, w: number, h: number) {
  g.fillStyle = 'rgba(255,255,255,.9)'; g.fillRect(x, y, w, h); g.fillStyle = 'rgba(244,185,82,.35)'; g.fillRect(x, y, w, h);
  g.setLineDash([26, 16]); g.lineWidth = 8; g.strokeStyle = '#92400e'; g.strokeRect(x + 6, y + 6, w - 12, h - 12); g.setLineDash([]);
}

/** A label that wraps round a jar or tin (W × H): the front in the middle, the back details at both ends (they meet
 *  behind). step 0 = clear (plain pack), 1 = label space, 2 = the brand. */
export function drawWrap(g: Ctx, step: number, a: LabelArt) {
  const { width: W, height: H } = g.canvas, m = W / 2;
  g.clearRect(0, 0, W, H);
  if (!step) return;
  if (step === 1) {
    dash(g, 0, 0, W, H); g.fillStyle = '#16213a'; g.textAlign = 'center'; g.textBaseline = 'middle';
    fit(g, 'YOUR LABEL', W * 0.23, 90, '800', a.display); g.fillText('YOUR LABEL', m, H * 0.43); g.fillText('HERE', m, H * 0.63);
    [0, W].forEach((x) => { fit(g, 'BACK DETAILS', W * 0.2, 60, '800', a.display); g.fillText('BACK DETAILS', x, H / 2); });
    return;
  }
  const { ink, accent } = labelInk(a.color), text = brandText(a.brand);
  g.fillStyle = a.color; g.fillRect(0, 0, W, H); g.fillStyle = accent; g.fillRect(0, H * 0.045, W, H * 0.018); g.fillRect(0, H * 0.937, W, H * 0.018);
  mark(g, a, m, H * 0.27, H * 0.15, ink, accent);
  g.fillStyle = ink; g.textAlign = 'center'; g.textBaseline = 'middle'; fit(g, text, W * 0.25, H * 0.17, '800', a.display); g.fillText(text, m, H * 0.575);
  g.fillStyle = accent; g.fillRect(m - W * 0.03, H * 0.675, W * 0.06, H * 0.014);
  g.fillStyle = ink; fit(g, a.product, W * 0.22, H * 0.095, '600', a.body); g.fillText(a.product, m, H * 0.775);
  [0, W].forEach((x) => details(g, a, x, H * 0.2, W * 0.25, ink, H * 0.1));
}

/** A stick pack's film (two faces side by side: front left, back right; 1024 × 1984). The plain film is light grey. */
export function drawStick(g: Ctx, step: number, a: LabelArt) {
  const { width: W, height: H } = g.canvas, w = W / 2;
  g.fillStyle = '#eff1f4'; g.fillRect(0, 0, W, H);
  if (!step) return;
  const side = (x: number, f: () => void) => { g.save(); g.translate(x + w / 2, H / 2); f(); g.restore(); };
  if (step === 1) {
    [0, w].forEach((x) => dash(g, x + 26, 150, w - 52, H - 300)); g.fillStyle = '#16213a'; g.textAlign = 'center'; g.textBaseline = 'middle';
    side(0, () => { g.rotate(-Math.PI / 2); fit(g, 'YOUR LABEL HERE', 1250, 190, '800', a.display); g.fillText('YOUR LABEL HERE', 0, 0); });
    side(w, () => { g.rotate(-Math.PI / 2); fit(g, 'BACK DETAILS', 1000, 150, '800', a.display); g.fillText('BACK DETAILS', 0, 0); });
    return;
  }
  const { ink, accent } = labelInk(a.color), text = brandText(a.brand);
  g.fillStyle = a.color; g.fillRect(0, 0, W, H); g.fillStyle = accent; g.fillRect(0, 150, W, 14); g.fillRect(0, H - 164, W, 14);
  mark(g, a, w / 2, 400, 125, ink, accent);
  side(0, () => {
    g.translate(-26, 250); g.rotate(-Math.PI / 2); g.fillStyle = ink; g.textAlign = 'center'; g.textBaseline = 'middle';
    fit(g, text, 1080, 200, '800', a.display); g.fillText(text, 0, -10); fit(g, a.product, 800, 88, '600', a.body); g.fillStyle = accent; g.fillText(a.product, 0, 140);
  });
  details(g, a, w * 1.5, 560, w * 0.9, ink, 62);
}

/** The canvas size of each pack's label (the 3D shapes are made for these proportions). */
export const ART_SIZE: Record<Shape, { w: number; h: number }> = { stick: { w: 1024, h: 1984 }, jar: { w: 2048, h: 470 }, tin: { w: 3072, h: 640 } };

/** Paints pack `shape`'s label at `step` on `g` (sized ART_SIZE[shape]). */
export function drawPackArt(g: Ctx, shape: Shape, step: number, a: LabelArt) {
  if (shape === 'stick') drawStick(g, step, a); else drawWrap(g, step, a);
}
