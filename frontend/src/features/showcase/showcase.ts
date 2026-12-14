// Showcase: the pure rules of the new home page (tests/site-pages.test.mjs checks them).

export type Logo = { name: string; logo: string | null };
export type Stat = { number: string; label: string };

/** The client logos in the hero: the admin's partner logos (Admin > Website > Partner logos), else the built-in
 *  names. A row with no name is skipped; the same name twice shows once. */
export function heroLogos(partners: Logo[] | null | undefined, builtIn: string[]): Logo[] {
  const seen = new Set<string>();
  const ok = (Array.isArray(partners) ? partners : []).filter((p) => {
    const name = typeof p?.name === 'string' ? p.name.trim() : '';
    if (!name || seen.has(name.toLowerCase())) return false;
    seen.add(name.toLowerCase());
    return true;
  });
  return ok.length ? ok.map((p) => ({ name: p.name.trim(), logo: typeof p.logo === 'string' && p.logo ? p.logo : null }))
    : builtIn.map((name) => ({ name, logo: null }));
}

/** A number apart from a short symbol ending ("400+" -> "400" and "+"; "10 k+", "98.5%", "5x"), so the ending can be
 *  gold as in the design. Words stay with the number ("400 tons", "2-3 days", "Since 2020" are not split). */
export function splitStat(value: unknown): { main: string; end: string } {
  if (typeof value !== 'string') return { main: '', end: '' };
  const v = value.trim();
  const m = /^(.*\d)(\s*[+%×xXkK]{1,3})$/.exec(v); // the space before the ending is kept as typed
  return m ? { main: m[1], end: m[2] } : { main: v, end: '' };
}

// How wide a value is in the big outlined style, in digit widths: a digit or an ending sign counts 1, a separator or a
// space half. A third of the page on a tablet fits about 6 (measured at 768px: "10,000+" = 6.5 runs over).
const BIG_MAX = 6;
const width = (v: string) => [...v].reduce((w, c) => w + (/[\d+%×xXkK]/.test(c) ? 1 : 0.5), 0);

/** Only a short plain number ("400", "1,000+", "2-3", "98.5%") gets the big outlined look; anything with words
 *  ("Since 2020", "Over 400+") or too wide ("10,000+", "2020–2025") is plain text, shown exactly as typed. */
export function isNumberStat(value: unknown): boolean {
  if (typeof value !== 'string' || !/^\d[\d.,\-–/]*\s*[+%×xXkK]{0,3}$/.test(value.trim())) return false;
  return width(value.trim()) <= BIG_MAX;
}

/** The numbers (Admin > Website > Hero, stats part): only rows with both a number and a label. None: no section. */
export function cleanStats(stats: Stat[] | null | undefined): Stat[] {
  return (Array.isArray(stats) ? stats : [])
    .filter((s) => typeof s?.number === 'string' && s.number.trim() && typeof s?.label === 'string' && s.label.trim())
    .map((s) => ({ number: s.number.trim(), label: s.label.trim() }));
}

/** The pack carousel with only a few packs: repeated in whole rounds until there are at least `min`, so one copy of
 *  the row is wider than the strip and the loop never slides into empty space. */
export function repeatToFill<T>(items: T[], min: number): T[] {
  if (!items.length || !(min > 0)) return items;
  const out: T[] = [];
  while (out.length < min) out.push(...items);
  return out;
}

/** The pack carousel's speed: one full loop in `seconds` (site_ui.ini pack_carousel_seconds; its range is checked by
 *  the backend, not repeated here). Only a value that can't be a duration (missing, not a number, 0 or less) uses
 *  the fallback 30, so a bad answer never stops the carousel. */
export function loopSeconds(seconds: unknown): number {
  return typeof seconds === 'number' && Number.isFinite(seconds) && seconds > 0 ? seconds : 30;
}

/** The pack ring (PackCarousel): where pack `i` of `n` stands when the ring has turned `pos` packs. The ring always has
 *  RING_SLOTS places, however many packs there are: more packs wait their turn instead of crowding together (only
 *  those within RING_FAR places of the front show). x and y are -1..1; the front pack (distance 0) is lowest,
 *  biggest and on top. Pure, so tests/site-pages.test.mjs checks it. */
export const RING_SLOTS = 10;
export const RING_FAR = 3.2;
export function ringPlace(i: number, pos: number, n: number) {
  const d = (((i + pos) % n) + n) % n;
  const signed = d > n / 2 ? d - n : d; // places from the front, minus = one way round
  const t = Math.abs(signed);
  const a = (signed / RING_SLOTS) * Math.PI * 2;
  const c = Math.cos(a);
  return {
    x: Math.sin(a),
    y: c,
    scale: 1.35 - (0.65 * Math.min(t, 2.5)) / 2.5,
    opacity: t <= 2.4 ? 1 - t * 0.08 : Math.max(0, (RING_FAR - t) / 0.8) * 0.8,
    hidden: t > RING_FAR,
    z: Math.round((c + 1) * 100),
  };
}

/** The CSS for a pack's place: in container units (cqw/cqh = a share of the ring's own box), so the server can write
 *  it and the page arrives with the packs already spread out, before (or without) any script. */
export function ringStyle(p: ReturnType<typeof ringPlace>) {
  return {
    transform: `translate3d(${(p.x * 40).toFixed(3)}cqw, ${(p.y * 16).toFixed(3)}cqh, 0) scale(${p.scale.toFixed(4)})`,
    opacity: String(Number(p.opacity.toFixed(4))),
    visibility: p.hidden ? ('hidden' as const) : ('visible' as const),
    zIndex: String(p.z),
  };
}
