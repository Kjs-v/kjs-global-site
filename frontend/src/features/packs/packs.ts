// Packs: the pure rules of the product page's pack picker (tests/site-pages.test.mjs checks them).

/** The icons we draw. Any other pack kind (a new one typed in Admin > Products) gets the plain box. */
export type PackIcon = 'stick' | 'sachet' | 'jar' | 'pouch' | 'tin' | 'bag' | 'box';

// The first match wins: a carton or box is a box whatever else it says ("Bulk carton"); a bag is a bag ("Zip lock bag")
const WORDS: [PackIcon, RegExp][] = [
  ['box', /\bcartons?\b|\bbox(es)?\b/],
  // Whole words, plurals too ("Sticker" is not a stick pack, "Baggage" not a bag)
  ['stick', /\bsticks?\b/],
  ['sachet', /\bsachets?\b/],
  ['jar', /\bjars?\b|\bbottles?\b/],
  ['bag', /\bbags?\b|\bsacks?\b|\btotes?\b|\bdrums?\b/],
  ['pouch', /\bpouch(es)?\b|\bdoypacks?\b|\bzip(lock)?\b/],
  ['tin', /\btins?\b|\bcans?\b|\bcanisters?\b/],
];

/** The icon for a pack kind as the admin typed it ("Stick pack 18 g", "Glass jar"): matched by its words, case
 *  ignored. Nothing matches (or not text): the plain box. */
export function iconFor(kind: unknown): PackIcon {
  const k = typeof kind === 'string' ? kind.toLowerCase() : '';
  return WORDS.find(([, re]) => re.test(k))?.[0] ?? 'box';
}

/** The big drawings of "Choose your pack" (PackArt): the icons, plus a PET jar apart from a glass one (the design draws
 *  them differently). A jar called PET or plastic is a PET jar; any other jar is glass. */
export type PackArt = PackIcon | 'pet';
export function artFor(kind: unknown): PackArt {
  const icon = iconFor(kind);
  return icon === 'jar' && typeof kind === 'string' && /\bpet\b|\bplastic\b/i.test(kind) ? 'pet' : icon;
}

export type PackChoice = { kind?: string | null; blend?: string | null; bulk?: string | null };

/** The visitor's choices as the first lines of the enquiry message ("Pack: Jar · Blend: Strong"). Only what was
 *  chosen; nothing chosen → empty (the form then starts blank). */
export function choiceMessage(product: string, c: PackChoice): string {
  const parts = [['Pack', c.kind], ['Blend', c.blend], ['Bulk size', c.bulk]]
    .filter(([, v]) => typeof v === 'string' && v.trim())
    .map(([k, v]) => `${k}: ${(v as string).trim()}`);
  return parts.length ? `${product}. ${parts.join(' · ')}` : '';
}

/** Does this product have pack data for the picker (Admin > Products pack lists)? */
export const hasPackData = (p: { blends?: unknown; bulk_sizes?: unknown; pack_kinds?: unknown }): boolean =>
  [p.blends, p.bulk_sizes, p.pack_kinds].some((l) => Array.isArray(l) && l.length > 0);
