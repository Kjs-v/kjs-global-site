// Which sections a page shows, in order (pure, so tests/lib.test.mjs checks it): the saved list, keeping only the
// sections the page has a block for, each once.
// - No list (API down, unknown page) or an empty one (the server never sends that): every block, its own order.
// - A list where nothing has a block here yet (the admin kept on only a section this page doesn't offer yet): none.
//   What the admin switched off never comes back on; PageBlocks then shows the page's fallback.
export function orderBlocks(saved: string[] | undefined | null, blocks: Record<string, unknown>): string[] {
  const known = Object.keys(blocks);
  if (!Array.isArray(saved) || saved.length === 0) return known;
  const seen = new Set<string>();
  return saved.filter((n) => typeof n === 'string' && known.includes(n) && !seen.has(n) && (seen.add(n), true));
}
