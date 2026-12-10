// What a list shows, kept in the page's address (?tab=disabled on Manage employees), so Back, a reload and a
// shared link open the same list again. Plain functions (no window here): the page reads window.location and writes with
// history.replaceState (no new history entry, no reload).

/** One value from a query string; with `allowed`, only one of those (anything else: ''). */
export function paramFrom(search: string, key: string, allowed?: readonly string[]): string {
  const v = new URLSearchParams(search).get(key) ?? '';
  return allowed && !allowed.includes(v) ? '' : v;
}

/** `href` with these values set; an empty value removes its key. Other keys and a #part stay as they are. */
export function withParams(href: string, values: Record<string, string>): string {
  const u = new URL(href);
  for (const [k, v] of Object.entries(values)) {
    if (v) u.searchParams.set(k, v);
    else u.searchParams.delete(k);
  }
  return u.href;
}
