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

// When the person last flipped the switch (ThemeSwitch): an /auth/me answer asked before that can't undo it
let pickedAt = 0;
export function markThemePicked() {
  pickedAt = Date.now();
}
export function pickedSince(time: number): boolean {
  return pickedAt >= time;
}
