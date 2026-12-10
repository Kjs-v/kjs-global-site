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

type ClickLike = {
  button: number;
  ctrlKey: boolean;
  metaKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
  target: EventTarget | null;
};

/** Was this a plain click (or Enter) on a link to `path` on this site, opening in this tab? A language prefix
 *  (/en/...) and ?query / #part don't matter; /admin/users/new is NOT /admin/users. Ctrl, Cmd, Shift, Alt and
 *  other mouse buttons open a new tab or window, so they don't count. */
export function isLinkToPage(e: ClickLike, path: string, origin: string): boolean {
  if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return false;
  const target = e.target as { closest?: (s: string) => unknown } | null;
  const a = target?.closest?.('a[href]') as
    | { getAttribute(n: string): string | null; hasAttribute(n: string): boolean }
    | null
    | undefined;
  if (!a || a.hasAttribute('download')) return false;
  const opensIn = a.getAttribute('target');
  if (opensIn && opensIn !== '_self') return false;
  let url: URL;
  try {
    url = new URL(a.getAttribute('href') ?? '', origin);
  } catch {
    return false;
  }
  if (url.origin !== origin) return false;
  const here = url.pathname.replace(/^\/[a-z]{2}(?=\/)/, '').replace(/\/+$/, '');
  return here === path;
}
