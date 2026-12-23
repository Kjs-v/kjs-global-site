// Where the KJS Bot button sits on a portal page. Pages with a bar of their own along the bottom (Apply Leave, Save
// settings) get it above the bar; the Chat page has none: KJS Bot is in its list, and Send is in that corner.
export type BotSpot = 'none' | 'corner' | 'above-bar';

const BAR_PAGES = ['/employee/attendance', '/admin/ticket-settings'];
const at = (path: string, page: string) => path === page || path.startsWith(`${page}/`);

export function botSpot(pathname: string): BotSpot {
  const path = pathname.replace(/^\/[^/]+(?=\/(admin|employee)(\/|$))/, ''); // a locale prefix
  if (at(path, '/employee/chat')) return 'none';
  return BAR_PAGES.some((p) => at(path, p)) ? 'above-bar' : 'corner';
}
