// Showcase: the pure rules of the new home page (tests/lib.test.mjs checks them).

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

/** The pack carousel's speed: one full loop in `seconds` (site_ui.ini pack_carousel_seconds, 5 to 120). An odd value
 *  is brought into range, so a bad setting never stops or races the carousel. */
export function loopSeconds(seconds: unknown): number {
  const n = typeof seconds === 'number' && Number.isFinite(seconds) ? seconds : 30;
  return Math.min(120, Math.max(5, n));
}
