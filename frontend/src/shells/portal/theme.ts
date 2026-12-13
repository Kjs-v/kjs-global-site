// The staff portal's light / dark theme (config/portal.ini theme_toggle; the choice is saved on the person's
// account, users.theme). Shared by the portal layouts (server: the script below) and the browser (PortalShell,
// ThemeSwitch). Colours: shared/ui/tokens.css and the dark map in app/globals.css.
//
// Its own class and its own browser key, never the website's (`dark`, `kjs-theme` in shells/site/theme.ts):
// the website's dark mode and the portal's never switch each other.

/** The class on <html> that turns the portal dark */
export const PORTAL_DARK = 'portal-dark';
/** A copy of the account's choice in this browser, only so the first paint is right (the account decides) */
export const PORTAL_THEME_KEY = 'kjs-portal-theme';

/** Runs before the page paints: dark if this browser last saw this account's choice as dark, so a dark-mode
 *  person never sees a white flash. /auth/me then confirms it (PortalShell). */
export function portalThemeScript(): string {
  return `(function(){try{document.documentElement.classList.toggle('${PORTAL_DARK}',localStorage.getItem('${PORTAL_THEME_KEY}')==='dark')}catch(e){}})()`;
}

/** Switches the page now and keeps the copy for the next first paint. */
export function applyPortalTheme(dark: boolean) {
  document.documentElement.classList.toggle(PORTAL_DARK, dark);
  try {
    localStorage.setItem(PORTAL_THEME_KEY, dark ? 'dark' : 'light');
  } catch {
    /* storage blocked (private window): the account still has it, the first paint may just be light */
  }
}

/** What the account says the page should be: dark only with its choice dark and both switches on (the dark
 *  colours exist only in the new look). */
export function accountWantsDark(me: { new_look?: boolean; theme_toggle?: boolean; theme?: string }): boolean {
  return Boolean(me.new_look && me.theme_toggle) && me.theme === 'dark';
}

// The switch's saves (ThemeSwitch): an /auth/me answer that overlaps one may carry the old choice (asked before
// the click, or answered before the save was stored), so its theme is ignored; the person's click stands.
let saving = 0;
let lastTouch = 0; // when a save last started or ended
let everPicked = false;
export function themeSaveStarted() {
  everPicked = true;
  saving++;
  lastTouch = Date.now();
}
export function themeSaveEnded() {
  saving = Math.max(0, saving - 1);
  lastTouch = Date.now();
}
/** True when an answer to a question sent at `time` may be older than the person's last choice */
export function pickedSince(time: number): boolean {
  return saving > 0 || lastTouch >= time;
}
/** True once the person used the switch in this tab */
export function themeEverPicked(): boolean {
  return everPicked;
}
