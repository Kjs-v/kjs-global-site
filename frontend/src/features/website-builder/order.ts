// Which sections a page shows, in order (pure, so tests/lib.test.mjs checks it): the saved list, keeping only the
// sections the page has a block for, each once. No list (API down, unknown page), or nothing left of it: every
// block in its own order, because a blank page is worse than a page with its default sections.
export function orderBlocks(saved: string[] | undefined | null, blocks: Record<string, unknown>): string[] {
  const known = Object.keys(blocks);
  if (!Array.isArray(saved)) return known;
  const seen = new Set<string>();
  const shown = saved.filter((n) => typeof n === 'string' && known.includes(n) && !seen.has(n) && (seen.add(n), true));
  return shown.length ? shown : known;
}
