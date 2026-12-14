'use client';
// Light / Dark switch on the Profile page (config/portal.ini theme_toggle). The choice is saved on the person's
// account (PATCH /auth/profile theme), so it follows them to every browser; the page changes at once.
// Hidden unless both theme_toggle and new_look are on (the dark colours exist only in the new look).
import { useState, useSyncExternalStore } from 'react';
import { api, ApiFailure } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { useMe } from '@/shared/lib/me';
import { accountEpoch, rememberAccount, rememberedAccount } from '@/shared/lib/portal-session';
import { applyPortalTheme, PORTAL_DARK, themeSaveEnded, themeSaveStarted } from './theme';

const SUN = <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>;
const MOON = <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></svg>;

// The switch shows what the page really is: PortalShell may change it after this switch appears (a newer
// /auth/me answer), so it watches the <html> class instead of keeping its own copy.
function watchPage(onChange: () => void) {
  const o = new MutationObserver(onChange);
  o.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
  return () => o.disconnect();
}
const pageIsDark = () => document.documentElement.classList.contains(PORTAL_DARK);

export default function ThemeSwitch() {
  const me = useMe();
  const dark = useSyncExternalStore(watchPage, pageIsDark, () => me.theme === 'dark');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  if (!me.theme_toggle || !me.new_look) return null;

  async function pick(next: boolean) {
    if (next === dark || busy) return;
    setErr('');
    setBusy(true);
    themeSaveStarted();
    applyPortalTheme(next); // at once: the save happens behind it
    const askedAt = accountEpoch(); // before the save: a log out meanwhile must not bring this account back
    try {
      const theme = next ? 'dark' : 'light';
      await api('/auth/profile', { method: 'PATCH', body: { theme } });
      // The account remembered for this tab too, so moving to an admin page doesn't show the old colours first.
      // Only the theme changes, on the newest remembered copy (PortalShell may have a newer one than `me`).
      const known = rememberedAccount();
      if (known) rememberAccount({ ...known, theme }, askedAt);
    } catch (e) {
      // The server said no (an answer with a status): back to what the account still says. No answer (status 0:
      // timeout, dropped line, gateway): it may have saved, so the page stays and the next account check decides
      const refused = e instanceof ApiFailure && e.status > 0;
      if (refused) applyPortalTheme(!next);
      setErr(refused ? 'Could not save the theme. Please try again.' : errorText(e, 'Could not save the theme.'));
    } finally {
      themeSaveEnded();
      setBusy(false);
    }
  }

  const btn = (on: boolean) =>
    `flex min-h-10 items-center gap-2 rounded-[9px] px-3.5 text-sm font-semibold transition motion-reduce:transition-none ${on ? 'bg-portal-card text-portal-ink shadow-portal' : 'text-portal-muted hover:text-portal-ink'}`;

  return (
    <div className="flex flex-col items-end gap-1">
      <div role="group" aria-label="Theme" className="flex rounded-xl border border-portal-line bg-portal-bg p-1">
        <button type="button" aria-pressed={!dark} disabled={busy} onClick={() => pick(false)} className={btn(!dark)}>{SUN}Light</button>
        <button type="button" aria-pressed={dark} disabled={busy} onClick={() => pick(true)} className={btn(dark)}>{MOON}Dark</button>
      </div>
      {err && <p role="alert" className="text-xs text-red-700">{err}</p>}
    </div>
  );
}
