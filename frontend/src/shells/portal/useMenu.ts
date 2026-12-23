'use client';
// Opening and closing the portal's menu (PortalShell draws it).
// Phone: it slides over the page like a dialog and is never remembered. Computer: `open` = pinned, remembered in this
// browser; not pinned, `peek` = slid out over the page by the mouse until the mouse leaves it (rules: menu-peek.ts).
import { useEffect, useRef, useState } from 'react';
import { HIDE_AFTER_MS, follow, isOutside, readPinned, savePinned, shouldOpen, staysOut, type Point } from './menu-peek';

// Phone = below Tailwind's `md` (768 px). One constant for every check in code (the classes use `md:`).
const PHONE = '(max-width: 767px)';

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

/** busy: the logout popup is up (its Escape only closes the popup). */
export function useMenu(busy: boolean) {
  // Read once when the frame starts, so a pinned menu is simply there (no slide on every page load). The server has
  // no window and gives false; the menu isn't drawn until the account has loaded anyway.
  const [open, setOpen] = useState(() => typeof window !== 'undefined' && !window.matchMedia(PHONE).matches && readPinned(() => localStorage));
  const [peek, setPeek] = useState(false);
  const isPhone = useIsPhone();
  const button = useRef<HTMLButtonElement>(null); // ☰
  const sidebar = useRef<HTMLElement>(null);
  const focusButton = useRef(false);
  const shown = open || peek;
  const overlay = open && isPhone;

  /** Opens (on a computer: pins) or closes it. focusButton: closed from inside the menu, see the next effect. */
  function setMenu(next: boolean, opts: { focusButton?: boolean } = {}) {
    setOpen(next);
    setPeek(false);
    focusButton.current = !next && Boolean(opts.focusButton);
    if (!window.matchMedia(PHONE).matches) savePinned(() => localStorage, next);
  }

  /** The pin in the menu. Unpinned with the mouse: the mouse is on the menu, so it stays until the mouse leaves. */
  function togglePin(pointerType?: string) {
    const stays = staysOut(pointerType);
    setMenu(!open, { focusButton: !stays });
    if (open && stays) setPeek(true);
  }

  // Closed from inside the menu (a link, the ✕, the backdrop, Escape): the keyboard focus would fall to the top of the
  // page as the menu becomes unreachable, so it goes to the ☰ button. After the close is drawn: on a phone the button
  // is unreachable (`inert`) while the menu is open.
  useEffect(() => {
    if (shown || !focusButton.current) return;
    focusButton.current = false;
    button.current?.focus();
  }, [shown]);

  // Escape closes the menu, but only when it is "in use": the focus is in it or on its button, or it covers the page.
  // Not for an Escape meant for something else (a form field, the Bell list).
  useEffect(() => {
    if (!shown) return;
    const close = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented || busy) return;
      const at = document.activeElement;
      const inside = Boolean(sidebar.current?.contains(at));
      if (peek) {
        focusButton.current = inside;
        setPeek(false);
      } else if (overlay || inside || at === button.current) setMenu(false, { focusButton: true });
    };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [shown, peek, overlay, busy]);

  // Phone, menu open: the page behind it can't be scrolled (it is also `inert`, see PortalShell)
  useEffect(() => {
    if (!overlay) return;
    const before = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = before;
    };
  }, [overlay]);

  // Not pinned: follow the mouse (a mouse only: touch and pen use ☰)
  const follows = !isPhone && !open;
  useEffect(() => {
    if (!follows) return;
    let trail: Point[] = [];
    let timer: number | undefined;
    const stay = () => { window.clearTimeout(timer); timer = undefined; };
    const hideSoon = () => {
      timer ??= window.setTimeout(() => {
        focusButton.current = Boolean(sidebar.current?.contains(document.activeElement));
        setPeek(false);
      }, HIDE_AFTER_MS);
    };
    const move = (e: PointerEvent) => {
      if (e.pointerType !== 'mouse') return;
      // A button is held: dragging a group or a card, or selecting text. Nothing opens or closes meanwhile
      if (e.buttons !== 0) { trail = []; stay(); return; }
      if (peek) {
        if (isOutside(e.clientX)) hideSoon();
        else stay();
        return;
      }
      trail = follow(trail, { x: e.clientX, y: e.clientY, t: e.timeStamp });
      // Not over an open dialog
      if (shouldOpen(trail) && !document.querySelector('[aria-modal="true"], dialog[open]')) setPeek(true);
    };
    const leave = () => { trail = []; if (peek) hideSoon(); }; // the mouse left the window
    window.addEventListener('pointermove', move);
    document.documentElement.addEventListener('pointerleave', leave);
    return () => {
      stay();
      window.removeEventListener('pointermove', move);
      document.documentElement.removeEventListener('pointerleave', leave);
    };
  }, [follows, peek]);

  return { open, shown, overlay, isPhone, button, sidebar, setMenu, togglePin, hidePeek: () => setPeek(false) };
}
