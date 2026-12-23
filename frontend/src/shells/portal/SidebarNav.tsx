'use client';
// The sidebar's list of links. A group's name opens its first page; its arrow opens and closes it like a dropdown.
// Groups (My work, Admin, People, …) can be
// put in any order by dragging their grip (⋮⋮) or with the arrow keys on it. Both choices are remembered in
// this browser (localStorage: a per-person convenience, nothing on the server).
import Link from 'next/link';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { type Me } from '@/shared/lib/api';
import { moveGroup, sortByOrder } from '@/shells/portal/nav-order';
import { useMonitorCount } from '@/features/monitoring/monitoring';
import { useUpdates } from '@/shared/lib/updates';
import { Icon } from '@/shared/ui/icons';
import { NAV, firstPage, navFor, pagesOf, renamedOpen, renamedOrder, type NavItem } from '@/shells/portal/nav';
import { useNoBoards } from '@/shells/portal/useNoBoards';

const DEFAULT_ORDER = NAV.map((g) => g.group);

// Remembered in this browser. Read/write can fail (private mode, blocked storage): then nothing is
// remembered and the defaults are used.
const ORDER_KEY = 'kjs_nav_order';
const OPEN_KEY = 'kjs_nav_open';
const UNDO_MS = 8000; // how long "Undo" shows after a reset
function load<T>(key: string, fallback: T): T {
  try {
    const v = localStorage.getItem(key);
    return v ? (JSON.parse(v) as T) : fallback;
  } catch {
    return fallback;
  }
}
function save(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {}
}

const startsAt = (pathname: string, href: string) => pathname === href || pathname.startsWith(href.endsWith('/') ? href : `${href}/`);
// The longest link the page starts with is the active one (Roles, not also Manage settings, on /admin/settings/roles)
// A link with tabs (Leads) stands for all its tabs' pages, so it stays lit on each of them
const ALL_HREFS = (): string[] => NAV.flatMap((g) => g.items.flatMap(pagesOf));
const isActive = (pathname: string, n: NavItem) =>
  pagesOf(n).some((href) => startsAt(pathname, href) && !ALL_HREFS().some((h) => h.length > href.length && startsAt(pathname, h)));

export default function SidebarNav({ me, pathname, onNavigate }: { me: Me; pathname: string; onNavigate: () => void }) {
  const u = useUpdates(me.id);
  const monitoring = useMonitorCount();
  // null in a section = not this person's (no permission, or the area is switched off): no badge
  const countOf = (n: NavItem): number => {
    if (n.badge === 'monitoring') return monitoring ?? 0;
    if (!u || !n.badge) return 0;
    if (n.badge === 'chat') return u.chat ?? 0;
    if (!u.leads) return 0;
    return n.badge === 'leads' ? u.leads.all : u.leads[n.badge];
  };
  const visible = navFor(me, useNoBoards(me.id));
  const many = visible.length > 1; // one group (most staff): a plain list, no headers to open or drag

  const [order, setOrder] = useState<string[]>(() => {
    const saved = load<unknown>(ORDER_KEY, DEFAULT_ORDER);
    // edited by hand: ignore; a renamed group keeps its place
    return Array.isArray(saved) ? renamedOrder(saved.filter((x): x is string => typeof x === 'string')) : DEFAULT_ORDER;
  });
  // Open or closed per group. Not chosen yet: only the group of the page you are on is open.
  const [open, setOpen] = useState<Record<string, boolean>>(() => {
    const saved = load<unknown>(OPEN_KEY, {});
    return saved && typeof saved === 'object' && !Array.isArray(saved) ? renamedOpen(saved as Record<string, boolean>) : {};
  });
  const groups = sortByOrder(visible.map((g) => g.group), order, DEFAULT_ORDER).map((n) => visible.find((g) => g.group === n)!);
  const activeGroup = visible.find((g) => g.items.some((n) => isActive(pathname, n)))?.group;
  const isOpen = (g: string) => !many || (open[g] ?? g === activeGroup);

  // Only one group is open at a time: opening one closes the others.
  const onlyOpen = (g: string): Record<string, boolean> => Object.fromEntries(DEFAULT_ORDER.map((x) => [x, x === g]));

  // Opening a page whose group is closed (a quick action, a link on a page): open that group and close
  // the others, so the current page is always visible in the sidebar
  useEffect(() => {
    if (activeGroup && !isOpen(activeGroup)) setOpen(onlyOpen(activeGroup));
  }, [activeGroup]); // eslint-disable-line react-hooks/exhaustive-deps

  function toggle(g: string) {
    const next = isOpen(g) ? { ...open, [g]: false } : onlyOpen(g);
    setOpen(next);
    save(OPEN_KEY, next);
  }
  // The heading's name: open this group (and close the others), whatever it was before
  function openOnly(g: string) {
    const next = onlyOpen(g);
    setOpen(next);
    save(OPEN_KEY, next);
  }

  // ----- Reordering -----
  const [dragging, setDragging] = useState<string | null>(null);
  const [said, setSaid] = useState(''); // read out by screen readers after a move
  const orderNow = useRef(groups.map((g) => g.group));
  orderNow.current = groups.map((g) => g.group);

  /** Puts group `g` at place `to` among the groups you can see; the full order (incl. groups you can't
   * see) is kept, so another account in this browser doesn't lose its own places. */
  function moveTo(g: string, to: number) {
    const next = moveGroup(orderNow.current, order, DEFAULT_ORDER, g, to);
    setUndo(null); // moved again: an older order must not come back over it
    setOrder(next);
    return next;
  }

  // Drag with the grip: pointer events work the same for mouse, touch and pen. While the pointer moves
  // over another group past its middle, the dragged group takes that group's place (the list changes
  // live, so you see where it will land). Saved when you let go.
  // The moves are followed on the whole window, not with pointer capture on the grip: when a group moves
  // down, React moves its block in the page, and a moved element loses its capture, so letting go was
  // never seen and the drag got stuck (PR #17 review).
  function onGripDown(e: React.PointerEvent<HTMLButtonElement>, g: string) {
    if (e.button !== 0) return;
    e.preventDefault();
    setDragging(g);
  }
  const dragRef = useRef<{ move: (e: PointerEvent) => void; up: () => void }>(null!);
  dragRef.current = { move: onDragMove, up: onDragUp }; // the newest versions (they read the current order)
  useEffect(() => {
    if (!dragging) return;
    const move = (e: PointerEvent) => dragRef.current.move(e);
    const up = () => dragRef.current.up();
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', up);
    return () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', up);
    };
  }, [dragging]);
  function onDragMove(e: PointerEvent) {
    if (!dragging) return;
    const over = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('[data-nav-group]');
    const target = over?.dataset.navGroup;
    if (!over || !target || target === dragging) return;
    const from = orderNow.current.indexOf(dragging);
    const to = orderNow.current.indexOf(target);
    const r = over.getBoundingClientRect();
    const middle = r.top + r.height / 2;
    // Only past the middle of the other group, so two groups of different heights don't flip back and forth
    if ((to > from && e.clientY > middle) || (to < from && e.clientY < middle)) moveTo(dragging, to);
  }
  function onDragUp() {
    if (!dragging) return;
    save(ORDER_KEY, order);
    setSaid(`${dragging} moved to place ${orderNow.current.indexOf(dragging) + 1} of ${orderNow.current.length}.`);
    setDragging(null);
  }
  // Keyboard: arrow up / down on the grip moves the group one place. Moving its block in the page takes the
  // focus away, so the focus is put back on the same grip right after the move is drawn (PR #17 review).
  const grips = useRef<Record<string, HTMLButtonElement | null>>({});
  const refocus = useRef<string | null>(null);
  useLayoutEffect(() => {
    if (!refocus.current) return;
    grips.current[refocus.current]?.focus();
    refocus.current = null;
  }, [order]);
  function onGripKey(e: React.KeyboardEvent<HTMLButtonElement>, g: string) {
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
    e.preventDefault();
    const from = orderNow.current.indexOf(g);
    const to = e.key === 'ArrowUp' ? from - 1 : from + 1;
    if (to < 0 || to >= orderNow.current.length) return;
    refocus.current = g;
    save(ORDER_KEY, moveTo(g, to));
    setSaid(`${g} moved to place ${to + 1} of ${orderNow.current.length}.`);
  }
  // Reset, with an Undo for a few seconds: `undo` = the order before it
  const [undo, setUndo] = useState<string[] | null>(null);
  const undoButton = useRef<HTMLButtonElement>(null);
  const resetButton = useRef<HTMLButtonElement>(null);
  const undone = useRef(false);
  function resetOrder() {
    setUndo(order);
    setOrder(DEFAULT_ORDER);
    save(ORDER_KEY, DEFAULT_ORDER);
    setSaid('Groups are back in the first order. You can undo this.');
  }
  function undoReset() {
    if (!undo) return;
    setOrder(undo);
    save(ORDER_KEY, undo);
    undone.current = true;
    setUndo(null);
    setSaid('Your order is back.');
  }
  useEffect(() => {
    // The button that was pressed is gone: the keyboard focus goes to the one in its place
    if (!undo) {
      if (undone.current) resetButton.current?.focus({ preventScroll: true });
      undone.current = false;
      return;
    }
    undoButton.current?.focus({ preventScroll: true });
    const t = window.setTimeout(() => setUndo(null), UNDO_MS);
    return () => window.clearTimeout(t);
  }, [undo]);
  const custom = many && visible.some((g, i) => g.group !== groups[i].group); // `visible` is in the default order

  return (
    <nav aria-label="Portal" className={`flex-1 space-y-1 overflow-y-auto px-2 pb-2 ${dragging ? 'cursor-grabbing select-none' : ''}`}>
      {groups.map((g) => {
        const shown = isOpen(g.group);
        const listId = `nav-${g.group.replace(/\W+/g, '-').toLowerCase()}`;
        const waiting = g.items.reduce((sum, n) => sum + countOf(n), 0);
        return (
          <div
            key={g.group}
            data-nav-group={g.group}
            // A thin line between groups (not above the first one)
            className={`rounded-lg transition-colors ${many ? 'border-t border-white/10 pt-1 first:border-t-0 first:pt-0' : ''} ${dragging === g.group ? 'bg-white/10 ring-1 ring-gold/60' : ''}`}
          >
            {many && (
              <div className="group/head flex items-center">
                <button
                  type="button"
                  aria-label={`Move ${g.group}. Drag, or use the up and down arrow keys.`}
                  ref={(el) => {
                    grips.current[g.group] = el;
                  }}
                  onPointerDown={(e) => onGripDown(e, g.group)}
                  onKeyDown={(e) => onGripKey(e, g.group)}
                  // touch-none: on a phone, dragging the grip moves the group instead of scrolling the sidebar
                  className="flex h-8 w-6 shrink-0 cursor-grab touch-none items-center justify-center rounded text-stone-600 opacity-60 hover:text-stone-300 hover:opacity-100 focus-visible:opacity-100 group-hover/head:opacity-100"
                >
                  <Icon name="grip" className="h-4 w-4" />
                </button>
                {/* The name goes to the group's first page (and opens the group); the arrow only opens / closes it.
                    Not draggable: dragging the name must not start a link drag (moving a group is the grip's job) */}
                <Link
                  href={firstPage(g) ?? pathname}
                  draggable={false}
                  onClick={() => {
                    openOnly(g.group);
                    onNavigate();
                  }}
                  className="flex flex-1 items-center gap-2 rounded-md py-2 pl-1 pr-2 text-left text-[11px] font-bold uppercase tracking-widest text-[#d93030] hover:bg-white/5 hover:brightness-125 newlook:text-[10.5px] newlook:tracking-[0.09em] newlook:text-[#8a94a6] newlook:hover:text-white newlook:hover:brightness-100"
                >
                  {/* Small bar before the group name, same colour as the name */}
                  <span aria-hidden className="h-3 w-[3px] shrink-0 rounded-full bg-[#d93030] newlook:hidden" />
                  <span className="flex-1">{g.group}</span>
                  {/* Closed: the count still shows on the group, so nothing waiting gets hidden */}
                  {!shown && waiting > 0 && (
                    <span className="min-w-[20px] rounded-full bg-gold px-1.5 text-center text-[11px] font-bold normal-case leading-5 tracking-normal text-ink">
                      {waiting > 99 ? '99+' : waiting}
                      <span className="sr-only"> waiting</span>
                    </span>
                  )}
                </Link>
                <button
                  type="button"
                  onClick={() => toggle(g.group)}
                  aria-expanded={shown}
                  aria-controls={listId}
                  aria-label={`${shown ? 'Close' : 'Open'} ${g.group}`}
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-[#d93030] hover:bg-white/5 hover:brightness-125 newlook:text-[#8a94a6] newlook:hover:text-white newlook:hover:brightness-100"
                >
                  <Icon name="chevron" className={`h-4 w-4 transition-transform duration-200 motion-reduce:transition-none ${shown ? 'rotate-180' : ''}`} />
                </button>
              </div>
            )}
            {shown && (
              <div id={listId} className={`space-y-0.5 pb-2 ${many ? 'animate-in fade-in slide-in-from-top-1 duration-150 motion-reduce:animate-none' : ''}`}>
                {g.items.map((n) => {
                  const active = isActive(pathname, n);
                  const count = countOf(n);
                  return (
                    <Link
                      key={n.href}
                      href={n.href}
                      aria-current={active ? 'page' : undefined}
                      onClick={onNavigate}
                      // Active link: a light lavender background and a lavender bar on its left edge. New look
                      // (config/portal.ini new_look): a soft gold fade and a gold bar, gold icon
                      className={`relative flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors newlook:motion-reduce:transition-none newlook:min-h-[38px] newlook:rounded-lg ${active ? 'bg-[#d8c1e1]/10 font-semibold text-white before:absolute before:inset-y-1.5 before:left-0 before:w-1 before:rounded-full before:bg-[#d8c1e1] newlook:bg-transparent newlook:bg-gradient-to-r newlook:from-portal-gold/20 newlook:to-portal-gold/[0.03] newlook:before:inset-y-2 newlook:before:w-[3px] newlook:before:bg-portal-gold' : 'text-[#D6D3D1] hover:bg-white/5 hover:text-white newlook:text-[#a9b2c3] newlook:hover:bg-white/[0.06] newlook:hover:text-white'}`}
                    >
                      <Icon name={n.icon} className={`h-[18px] w-[18px] shrink-0 ${active ? 'text-[#d8c1e1] newlook:text-portal-gold' : 'text-stone-500 newlook:text-[#8a94a6]'}`} />
                      {/* Long names wrap: "Employee Monitoring" with its count does not fit on one line */}
                      <span className="min-w-0 flex-1 leading-tight">{n.label}</span>
                      {count > 0 && (
                        <span className="min-w-[20px] rounded-full bg-gold px-1.5 text-center text-[11px] font-bold leading-5 text-ink">
                          {count > 99 ? '99+' : count}
                          <span className="sr-only">{n.badge === 'chat' ? ' unread' : n.badge === 'monitoring' ? ' waiting' : ' new'}</span>
                        </span>
                      )}
                    </Link>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
      {custom && !undo && (
        <button ref={resetButton} type="button" onClick={resetOrder} title="Put the groups back in their first order"
          className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg border border-white/15 px-3 py-2 text-xs font-semibold text-stone-300 transition-colors hover:bg-white/10 hover:text-white">
          <Icon name="undo" className="h-3.5 w-3.5" />
          Reset order
        </button>
      )}
      {undo && (
        // The text is where Reset order was, so a double click on that doesn't undo at once
        <div className="mt-3 flex items-center gap-2 rounded-lg bg-white/5 py-1 pl-3 pr-1 text-xs text-stone-300">
          <span className="flex-1">Order reset</span>
          <button ref={undoButton} type="button" onClick={undoReset} className="rounded-md px-3 py-1.5 font-semibold text-gold hover:bg-white/10">Undo</button>
        </div>
      )}
      <p aria-live="polite" className="sr-only">{said}</p>
    </nav>
  );
}
