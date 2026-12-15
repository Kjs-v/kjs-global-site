'use client';
// Shared frame for /employee and /admin pages: loads "who am I", shows a sidebar
// filtered by permissions (hidden until the ☰ button slides it in), and sends people to login when
// their session has ended.
import Image from 'next/image';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiFailure, type Me } from '@/shared/lib/api';
import { areaOfPath, canSee, onModuleOff } from '@/shared/lib/modules';
import { accountEpoch, forgetAccount, rememberAccount, rememberedAccount } from '@/shared/lib/portal-session';
import AccountMenu, { Avatar, LogoutDialog, LogoutIcon, RoleBadge } from './AccountMenu';
import Bell from './Bell';
import MonitorBell from '@/features/monitoring/MonitorBell';
import NoticePopups from '@/features/notifications/NoticePopups';
import { useMentionAttention, useMentionsWaiting, useTabHidden } from '@/features/notifications/useMentionAttention';
import { mentionTitle } from '@/features/notifications/attention';
import ReportProblem from '@/features/notifications/ReportProblem';
import SidebarNav from './SidebarNav';
import QuickFind from './QuickFind';
import { mayOpen, pageName } from './nav';
import CloseFrom from './CloseFrom';
import ProfileLink from './ProfileLink';
import { accountWantsDark, applyPortalTheme, pickedSince, themeEverPicked } from './theme';
import { ToastProvider } from '@/shared/ui/Toast';
import Loading from '@/shared/ui/Loading';
import { Icon } from '@/shared/ui/icons';
import { asset } from '@/shared/lib/assets';
import { MeContext } from '@/shared/lib/me';
import { FALLBACK_DRAFT_HOURS, clearAllDrafts, sweepOldDrafts } from '@/shared/lib/drafts';
import { hasUnsaved, leavesPage, okToLeave } from '@/shared/lib/leave-guard';
import { fullAccess } from '@/shared/lib/can';
import '@/shared/ui/tokens.css'; // the new portal look's colours (on with config/portal.ini new_look)


// "Who am I", asked on every page: loading, ready (the account), or error (server down, unreachable, or no
// answer within ME_TIMEOUT_MS: never a wait with no end). "Logged out" goes to the login page instead.
type Status = { state: 'loading' } | { state: 'ready'; me: Me } | { state: 'error'; requestId: string | null };
const ME_TIMEOUT_MS = 15_000;

// The account is remembered for the tab (shared/lib/portal-session.ts): moving between admin and employee pages
// then shows the page at once.

// The sidebar. Phone = below Tailwind's `md` (768 px): there it slides OVER the page like a dialog; on a
// computer it moves the page aside. One constant for every check in code (the classes use `md:`).
const PHONE = '(max-width: 767px)';
const MENU_KEY = 'kjs_menu_open'; // this browser tab only: a new tab or a new visit starts hidden

/** Whether the screen is phone-sized, kept up to date when the window is resized. */
function useIsPhone() {
  const [phone, setPhone] = useState(false);
  useEffect(() => {
    const q = window.matchMedia(PHONE);
    setPhone(q.matches);
    const change = () => setPhone(q.matches);
    q.addEventListener('change', change);
    return () => q.removeEventListener('change', change);
  }, []);
  return phone;
}

export default function PortalShell({ children, requirePerm }: { children: React.ReactNode; requirePerm?: string }) {
  const pathname = usePathname();
  // requirePerm, and this page's rule in PAGES (shells/portal/nav.ts; admin pages), not its menu link
  const may = useCallback((m: Me) => (!requirePerm || m.permissions.includes(requirePerm)) && mayOpen(pathname, m.permissions), [requirePerm, pathname]);
  const [status, setStatus] = useState<Status>(() => {
    const known = rememberedAccount();
    return known && may(known) ? { state: 'ready', me: known } : { state: 'loading' };
  });
  // The sidebar: hidden by default on every screen; the ☰ button slides it in and out (see the render below).
  // On a computer, an open sidebar stays open in this tab (also between admin and employee pages, which each
  // have their own frame, and after a reload); it is never reopened on a phone, where it would cover the page.
  // Read once when the frame starts, so a remembered sidebar is simply there (no slide on every page load).
  // The server has no window and gives false; the sidebar isn't drawn until the account has loaded anyway.
  const [menuOpen, setMenuOpen] = useState(() => {
    try {
      return typeof window !== 'undefined' && !window.matchMedia(PHONE).matches && sessionStorage.getItem(MENU_KEY) === '1';
    } catch {
      return false; // storage blocked (private mode): start hidden
    }
  });
  const isPhone = useIsPhone();
  const [confirmLogout, setConfirmLogout] = useState(false); // the "See you soon" popup
  const [loggingOut, setLoggingOut] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const openFind = useRef<(() => void) | null>(null); // Ctrl K quick find (QuickFind), also from the sidebar's button
  const sidebar = useRef<HTMLElement>(null);
  const focusButtonAfterClose = useRef(false);
  const latest = useRef(0); // only the newest answer counts (an older, slower one is ignored)
  const router = useRouter();

  const loadMe = useCallback(() => {
    const n = ++latest.current;
    // After an error (a page change, Back, or "Try again"): the spinner while asking again. A page that is
    // already showing stays as it is while its account is re-checked.
    setStatus((s) => (s.state === 'error' ? { state: 'loading' } : s));
    const askedAt = accountEpoch();
    const sentAt = Date.now();
    api<Me>('/auth/me', { timeoutMs: ME_TIMEOUT_MS })
      .then((m) => {
        if (n !== latest.current) return; // an older question, or this frame is gone / logging out
        rememberAccount(m, askedAt);
        // Every answer sets the theme (another device, or the admin turning the switch off, may have changed it),
        // unless it overlaps a save of the switch here: the person's newer choice stands
        if (!pickedSince(sentAt)) applyPortalTheme(accountWantsDark(m));
        if (!may(m)) router.replace('/employee/dashboard');
        else setStatus({ state: 'ready', me: m });
      })
      .catch((e) => {
        if (n !== latest.current) return;
        if (e instanceof ApiFailure && e.status === 401) {
          forgetAccount();
          applyPortalTheme(false); // the next person on this browser starts from light
          // With the query string, so /admin/leads?status=new comes back as it was (CR28)
          router.replace(`/employee/login?next=${encodeURIComponent(pathname + window.location.search)}`);
        }
        // A page already showing keeps showing (one failed re-check); else say so, with the error code
        else setStatus((s) => (s.state === 'ready' ? s : { state: 'error', requestId: e instanceof ApiFailure ? e.body.request_id : null }));
      });
  }, [may, router, pathname]);

  useEffect(() => {
    loadMe();
  }, [loadMe]);
  // A half-filled form (shared/lib/leave-guard): a click on any link that leaves the page (sidebar, heading, menu, a
  // link in the page) asks "Leave anyway?" first. Listened to on window in the capture phase: window comes before
  // document, where React (the link, the sidebar's own handler) and other capture listeners (the loading bar,
  // NavigationProgress; the Employees page) sit, so a No stops all of them (PR #142 review).
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null;
      if (!a || !hasUnsaved() || !leavesPage(e, { href: a.href, target: a.target, download: a.hasAttribute('download') }, window.location.href)) return;
      if (okToLeave()) return;
      e.preventDefault();
      e.stopPropagation();
    };
    window.addEventListener('click', onClick, true);
    return () => window.removeEventListener('click', onClick, true);
  }, []);
  // Drafts older than draft_hours go when the portal opens, anyone's (shared/lib/drafts.ts sweepOldDrafts)
  const draftHours = status.state === 'ready' ? status.me.draft_hours ?? FALLBACK_DRAFT_HOURS : null;
  useEffect(() => {
    if (draftHours !== null) sweepOldDrafts(window.localStorage, draftHours, Date.now());
  }, [draftHours]);
  // The account we already have may not open this admin page: away at once, without waiting for the re-check
  // (which may also fail and would leave the page on Loading)
  const denied = status.state === 'ready' && !may(status.me);
  useEffect(() => {
    if (denied) router.replace('/employee/dashboard');
  }, [denied, router]);
  // The server said an area is switched off (it changed while this tab was open): ask "who am I" again, so the
  // sidebar drops it and its pages show "Not available yet"
  useEffect(() => onModuleOff(loadMe), [loadMe]);
  // Frame gone (left the portal): answers still on their way are ignored
  useEffect(() => () => void latest.current++, []);
  // Light or dark (config/portal.ini theme_toggle, the account's users.theme): the account decides, the page follows.
  // Only when the account's answer CHANGES (the values, not the object), so an answer that was already on its way
  // when the person flipped the switch on their Profile can't flip the page back.
  // The dark colours exist only in the new look (tokens.css, globals.css), so both switches must be on
  const dark = status.state === 'ready' && accountWantsDark(status.me);
  const known = status.state === 'ready';
  useEffect(() => {
    // Not after the person used the switch in this tab: from then on only fresh answers (loadMe) set it
    if (known && !themeEverPicked()) applyPortalTheme(dark);
  }, [known, dark]);
  // The browser tab: "Holidays · KJS Admin" (the page's menu name), not the website's title. Pages are client
  // components (no metadata of their own), so it is set here. Next puts the website's <title> back on its own
  // (also when only the ?query changes, e.g. picking a person in Monitoring), so we watch <head> and set it again.
  // A mention waits and you look at another tab or window: the title blinks "(1) You were mentioned"; it stops
  // when you come back (the bell keeps shaking until opened). Hidden tabs may slow the blink down; that's fine.
  const area = status.state === 'ready' && fullAccess(status.me) ? 'KJS Admin' : 'KJS Portal';
  const mentions = useMentionsWaiting();
  const blinking = useTabHidden() && mentions > 0;
  const [blink, setBlink] = useState(0);
  useEffect(() => {
    if (!blinking) return;
    const t = window.setInterval(() => setBlink((b) => b + 1), 1000);
    return () => window.clearInterval(t);
  }, [blinking]);
  const showMention = blinking && blink % 2 === 0;
  useEffect(() => {
    const name = pageName(pathname);
    const page = name ? `${name} · ${area}` : area;
    const want = showMention ? mentionTitle(mentions) : page;
    const apply = () => { if (document.title !== want) document.title = want; };
    apply();
    const watch = new MutationObserver(apply);
    watch.observe(document.head, { childList: true, subtree: true, characterData: true });
    return () => watch.disconnect();
  }, [pathname, area, showMention, mentions]);

  // Opens or closes it, and remembers the choice for this tab (computer only; storage can be blocked in
  // private mode: then it just isn't remembered)
  function setMenu(open: boolean, { focusButton = false } = {}) {
    setMenuOpen(open);
    focusButtonAfterClose.current = !open && focusButton;
    try {
      if (!window.matchMedia(PHONE).matches) sessionStorage.setItem(MENU_KEY, open ? '1' : '0');
    } catch {}
  }
  // Closed from inside the sidebar (a link, the ✕, the backdrop, Escape): the keyboard focus would fall to the
  // top of the page as the sidebar becomes unreachable, so it goes to the ☰ button. After the close is drawn:
  // on a phone the button is unreachable (`inert`) while the menu is open.
  useEffect(() => {
    if (menuOpen || !focusButtonAfterClose.current) return;
    focusButtonAfterClose.current = false;
    menuButton.current?.focus();
  }, [menuOpen]);

  // Escape closes the sidebar, but only when it is "in use": the focus is in it or on its button, or it covers
  // the page (phone). Not for an Escape meant for something else (a form field, the Bell list).
  const overlay = menuOpen && isPhone;
  useEffect(() => {
    if (!menuOpen) return;
    const close = (e: KeyboardEvent) => {
      // Not while the logout popup is up: its Escape only closes the popup
      if (e.key !== 'Escape' || e.defaultPrevented || confirmLogout) return;
      const at = document.activeElement;
      if (overlay || sidebar.current?.contains(at) || at === menuButton.current) setMenu(false, { focusButton: true });
    };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [menuOpen, overlay, confirmLogout]);

  // Phone, menu open: the page behind it can't be scrolled (it is also `inert`, see the render)
  useEffect(() => {
    if (!overlay) return;
    const before = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = before;
    };
  }, [overlay]);

  // Goes to the login page even if the server is silent or fails (the error screen offers this exactly then).
  // `?bye=1` makes the login page say "You've logged out safely".
  async function logout() {
    setLoggingOut(true);
    latest.current++; // a "who am I" still on its way is ignored (no page update, nothing remembered)
    forgetAccount();
    applyPortalTheme(false); // the next person to log in on this browser starts from light, not my choice
    clearAllDrafts(window.localStorage); // half-filled forms (shared/lib/drafts.ts) aren't left for the next person
    await api('/auth/logout', { method: 'POST', timeoutMs: 5_000, safeToRepeat: true }).catch(() => undefined);
    router.replace('/employee/login?bye=1');
  }

  // While the account loads (also right after logging in: the login spinner carries on here). Each page
  // then shows its own Loading while its data comes.
  // Also while moving to an admin page this account may not open: the redirect is on its way, and the page
  // must not render and fire requests that fail with 403 meanwhile
  if (status.state === 'loading' || (status.state === 'ready' && !may(status.me)))
    return (
      // portal-wait: these screens come before the account (so before .portal-new); with a dark choice they are dark
      // too (globals.css), so a dark-mode person sees no white flash while it loads
      <div className="portal-wait flex min-h-screen items-center justify-center">
        <Loading />
      </div>
    );
  // Never a dead end: try again, or log out (the sidebar with Log out isn't shown without the account)
  if (status.state === 'error')
    return (
      <div role="alert" className="portal-wait flex min-h-screen flex-col items-center justify-center gap-3 p-4 text-center text-sm text-slate-600">
        <p>Could not load your account. The server may be busy; please try again.</p>
        <div className="flex gap-2">
          <button onClick={loadMe} className="btn-dark">Try again</button>
          <button onClick={logout} className="btn-ghost">Log out</button>
        </div>
        {status.requestId && (
          <p className="text-xs text-slate-400">
            If this keeps happening, send this code to the admin: <span className="select-all font-mono">{status.requestId}</span>
          </p>
        )}
      </div>
    );
  const me = status.me;
  // A page of a portal area switched off for this person (config/modules.ini): "Not available yet" instead
  const hidden = !canSee(me, areaOfPath(pathname));
  const isAttendance = !hidden && pathname.includes('/employee/attendance');

  // Sidebar: always on the page, slid out of view when closed (a smooth slide both ways; none for "reduce
  // motion"). Closed, it is `inert`: its links can't be reached with Tab or a screen reader. On a computer the
  // page moves aside at once to make room (only the sidebar is animated: animating the page's width would make
  // big tables stutter); on a phone it slides OVER the page, with a backdrop and its own ✕, and the page
  // behind it is `inert` until it closes.
  return (
    <MeContext.Provider value={me}>
      <ToastProvider>
      {/* portal-new: the new look (config/portal.ini new_look): new values for the old colour names, and the
          newlook: classes (shared/ui/tokens.css, tailwind.config.ts) */}
      <div className={`${isAttendance ? 'h-screen w-screen overflow-hidden flex flex-col bg-white select-none' : 'min-h-screen bg-paper'} ${me.new_look ? 'portal-new' : ''}`}>
        <aside
          ref={sidebar}
          id="portal-sidebar"
          inert={!menuOpen}
          className={`fixed inset-y-0 left-0 z-40 print:hidden flex w-64 flex-col border-r border-white/5 bg-gradient-to-b from-ink to-ink-soft text-stone-200 newlook:bg-[radial-gradient(120%_40%_at_0%_0%,rgb(244_185_82/0.10),transparent_60%),linear-gradient(180deg,rgb(var(--portal-navy)),rgb(var(--portal-navy-2)))] transition-transform duration-300 ease-out motion-reduce:transition-none md:w-60 ${menuOpen ? 'translate-x-0 shadow-xl' : '-translate-x-full'}`}
        >
          <div className="relative p-4">
            {/* Phone: the open sidebar covers the ☰/✕ button in the top bar, so it has its own */}
            <button
              onClick={() => setMenu(false, { focusButton: true })}
              aria-label="Close menu"
              className="absolute right-2 top-2 flex h-9 w-9 items-center justify-center rounded text-lg text-stone-300 hover:bg-white/10 md:hidden"
            >
              <span aria-hidden>✕</span>
            </button>
            <Image src={asset('/images/kjs/logo/Kjs.png')} alt="KJS India" width={120} height={28} className="h-7 w-auto" />
            <p className="mt-1 text-[11px] uppercase tracking-widest text-gold newlook:font-bold newlook:tracking-[0.1em]">{fullAccess(me) ? 'Admin console' : 'Employee portal'}</p>
          </div>
          {/* Quick find: the same as Ctrl K, for people who don't use the keyboard */}
          <div className="px-3 pb-2">
            <button type="button" onClick={() => openFind.current?.()}
              className="flex w-full items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-left text-sm text-stone-400 hover:bg-white/10 hover:text-stone-200">
              <Icon name="search" className="h-4 w-4 shrink-0" />
              <span className="flex-1">Find a page</span>
              <kbd className="hidden rounded border border-current px-1 text-[10px] opacity-75 md:inline">Ctrl K</kbd>
            </button>
          </div>
          {/* The links: groups open and close, and can be dragged into any order (SidebarNav) */}
          <SidebarNav me={me} pathname={pathname} onNavigate={() => isPhone && setMenu(false, { focusButton: true })} />
          {/* Profile card: who is logged in (opens your Profile: it has no menu link), and Log out (asks first, like
              the top-right menu) */}
          <div className="border-t border-white/10 p-3">
            <ProfileLink onOpen={() => isPhone && setMenu(false, { focusButton: true })}
              className="flex items-center gap-3 rounded-lg bg-white/5 p-2 transition-colors hover:bg-white/10 newlook:rounded-xl newlook:border newlook:border-white/[0.08] focus-visible:outline focus-visible:outline-2 focus-visible:outline-gold">
              <Avatar name={me.name} className="h-9 w-9 text-sm ring-offset-ink" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-white">{me.name}</p>
                <RoleBadge me={me} dark />
                <span className="sr-only">: open your profile</span>
              </div>
            </ProfileLink>
            <button
              onClick={() => setConfirmLogout(true)}
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-lg border border-white/15 px-3 py-2 text-sm font-semibold text-stone-300 transition-colors hover:border-red-400/60 hover:bg-red-500/15 hover:text-white"
            >
              <LogoutIcon />
              Log out
            </button>
          </div>
        </aside>
        {menuOpen && <div aria-hidden className="fixed inset-0 z-30 bg-black/30 md:hidden" onClick={() => setMenu(false, { focusButton: true })} />}
        <div inert={overlay} className={`min-w-0 ${isAttendance ? 'flex-1 flex flex-col overflow-hidden' : ''} ${menuOpen ? 'md:pl-60 print:!pl-0' : ''}`}>
          {/* New look (config/portal.ini new_look): taller, see-through white with a blur, softer line */}
          <header className={`sticky top-0 z-20 print:hidden flex h-11 items-center justify-between gap-2 border-b border-stone-200 bg-white px-4 shrink-0 newlook:h-14 newlook:border-portal-line newlook:md:px-6 ${isAttendance ? 'shadow-none' : 'backdrop-blur newlook:bg-white/85 newlook:backdrop-saturate-150'}`}>
            <div className="flex items-center gap-3">
              <button
                ref={menuButton}
                onClick={() => setMenu(!menuOpen)}
                aria-expanded={menuOpen}
                aria-controls="portal-sidebar"
                aria-label={menuOpen ? 'Close menu' : 'Open menu'}
                className="flex h-8 w-8 items-center justify-center rounded text-base hover:bg-stone-100 newlook:h-9 newlook:w-9 newlook:rounded-[10px] newlook:border newlook:border-portal-line newlook:text-portal-text newlook:hover:bg-portal-bg"
              >
                <span aria-hidden>{menuOpen ? '✕' : '☰'}</span>
              </button>
              <span className="font-semibold text-sm text-slate-800 newlook:font-display newlook:text-[15px] newlook:font-bold newlook:text-portal-ink">KJS {fullAccess(me) ? 'Admin' : 'Portal'}</span>
            </div>
            <div className="ml-auto flex items-center gap-2">
              <ReportProblem />
              <Bell meId={me.id} admin={fullAccess(me)} shakeSeconds={me.limits?.bell_shake_seconds} />
              <MonitorBell me={me} />
              {/* Avatar menu with Log out, on every screen: the sidebar (with its own Log out) starts hidden */}
              <AccountMenu me={me} onLogout={() => setConfirmLogout(true)} />
            </div>
          </header>
          {/* Full-bleed for full-screen attendance workspace, padded container for standard pages */}
          {isAttendance ? (
            <div key={pathname} className="flex-1 w-full overflow-hidden flex flex-col">
              {children}
            </div>
          ) : (
            <div key={pathname} className="relative mx-auto max-w-6xl p-4 animate-in fade-in slide-in-from-bottom-1 duration-300 motion-reduce:animate-none md:p-8">
              {!hidden && <CloseFrom />}
              {hidden ? <NotAvailable /> : children}
            </div>
          )}
        </div>
        <NoticePopups me={me} />
        <MentionAttention me={me} />
        {/* Opening closes the phone menu (it would stay over the new page); closing puts the focus on ☰ there
            (the Find a page button is unreachable in the closed menu) */}
        <QuickFind me={me} openRef={openFind}
          onOpen={() => { if (isPhone && menuOpen) setMenu(false); }}
          onClose={() => { if (isPhone) menuButton.current?.focus(); }} />
        {/* Outside the `inert` page and sidebar, so it works whichever one opened it */}
        <LogoutDialog open={confirmLogout} name={me.name} busy={loggingOut} onConfirm={logout} onClose={() => setConfirmLogout(false)} />
      </div>
      </ToastProvider>
    </MeContext.Provider>
  );
}

/** A page of a portal area that isn't released for this person yet (config/modules.ini). */
function NotAvailable() {
  return (
    <div className="space-y-3">
      <h1 className="text-2xl font-bold">Not available yet</h1>
      <div className="card p-6 text-sm text-slate-600">
        <p>This part of the portal isn&apos;t switched on yet. It will appear in the menu when it is.</p>
        <Link href="/employee/dashboard" className="btn-dark mt-4 inline-flex">Go to My day</Link>
      </div>
    </div>
  );
}

/** Listens for new @mentions (chime, shaking bell, blinking title): features/notifications/useMentionAttention.ts. */
function MentionAttention({ me }: { me: Me }) {
  useMentionAttention(me);
  return null;
}
