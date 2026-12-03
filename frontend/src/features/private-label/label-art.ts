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

/** The brand name as the label shows it: trimmed, spaces squeezed, no control characters, at most BRAND_MAX
 *  characters (cut on a whole character, never inside an emoji). Empty → "Your Brand". */
export function brandText(input: unknown): string {
  // Line breaks and tabs become spaces first (else "Line\nbreak" would run together); other control characters go
  const s = typeof input === 'string' ? input.replace(/\s+/g, ' ').replace(/[\u0000-\u001f\u007f]/g, '').trim() : '';
  const chars = [...s];
  return chars.length ? chars.slice(0, BRAND_MAX).join('').trim() : 'Your Brand';
}

/** The colour by name; unknown → the first. */
export const colorOf = (name: unknown) => LABEL_COLORS.find((c) => c.name === name) ?? LABEL_COLORS[0];

/** The font size that fits `text` in `width` (a rough width per character), between 40 and 120 px. */
export function fitSize(text: string, width: number): number {
  const per = 0.62; // average character width as a share of the font size (bold sans)
  return Math.max(40, Math.min(120, Math.floor(width / Math.max(1, [...text].length) / per)));
}

/** The visitor's idea for the enquiry: "Private label idea: brand "Kopi", Forest green label, jar." */
export function ideaMessage(brand: unknown, color: unknown, shape: unknown): string {
  const s = SHAPES.includes(shape as Shape) ? (shape as Shape) : 'jar';
  return `Private label idea: brand "${brandText(brand)}", ${colorOf(color).name} label, ${s}.`;
}

/** Paints the label (1024 × 512) for the brand and colour. */
export function drawLabel(ctx: CanvasRenderingContext2D, brand: string, color: (typeof LABEL_COLORS)[number], product: string) {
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
  // The label wraps all round a jar or tin: the name keeps to the middle 2/9 (about 80 degrees), so the whole of it
  // is on the front when the pack faces you
  const text = brandText(brand);
  ctx.font = `800 ${fitSize(text, w / 4.5)}px system-ui, sans-serif`;
  ctx.fillText(text, w / 2, h * 0.45);
  ctx.font = '600 34px system-ui, sans-serif';
  ctx.fillText(product, w / 2, h * 0.68);
  ctx.font = '500 22px system-ui, sans-serif';
  ctx.globalAlpha = 0.7;
  ctx.fillText('Made by KJS India · Hyderabad', w / 2, h * 0.84);
  ctx.globalAlpha = 1;
}
