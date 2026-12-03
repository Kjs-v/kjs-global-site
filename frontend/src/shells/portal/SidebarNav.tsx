'use client';
// The sidebar's list of links. Groups (My work, Admin, People, …) open and close like a dropdown, and can be
// put in any order by dragging their grip (⋮⋮) or with the arrow keys on it. Both choices are remembered in
// this browser (localStorage: a per-person convenience, nothing on the server).
import Link from 'next/link';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { type Me } from '@/shared/lib/api';
import { areaOfPath, canSee } from '@/shared/lib/modules';
import { moveGroup, sortByOrder } from '@/shells/portal/nav-order';
import { useMonitorCount } from '@/features/monitoring/monitoring';
import { useUpdates } from '@/shared/lib/updates';
import { Icon, type IconName } from '@/shared/ui/icons';

// One sidebar config for everyone; each link names the permission it needs (null = every staff
// member, a list = any one of them). A link of a portal area switched off for this person
// (config/modules.ini, shared/lib/modules.ts: found from the link itself) is hidden too.
// `badge` = the link shows a count from the portal's 30-second check (shared/lib/updates.ts): things waiting for
// approval, unread chat messages, or new (not yet contacted) leads: all, Koko's, internal. `monitoring` = unlock
// requests waiting and open alerts (features/monitoring/monitoring.ts).
type Badge = 'approvals' | 'chat' | 'leads' | 'koko' | 'internal' | 'monitoring';
type NavItem = { href: string; label: string; icon: IconName; perm: string | string[] | null; badge?: Badge };
type NavGroup = { group: string; items: NavItem[] };
const allowed = (perm: NavItem['perm'], mine: string[]) =>
  perm === null || (Array.isArray(perm) ? perm.some((p) => mine.includes(p)) : mine.includes(perm));
const APPROVE_PERMS = ['staff.approve', 'attendance.manage', 'files.approve'];
const NAV: NavGroup[] = [
  {
    group: 'My work',
    items: [
      { href: '/employee/dashboard', label: 'Today', icon: 'sun', perm: null },
      { href: '/employee/chat', label: 'Chat', icon: 'chat', perm: null, badge: 'chat' },
      { href: '/employee/attendance', label: 'My attendance', icon: 'clock', perm: null },
      { href: '/employee/monitoring', label: 'My activity', icon: 'chart', perm: null },
      { href: '/employee/batches', label: 'My batches', icon: 'layers', perm: null },
      { href: '/employee/order-boards', label: 'My order boards', icon: 'board', perm: null },
      { href: '/employee/me', label: 'Profile', icon: 'user', perm: null },
    ],
  },
  {
    // Same pages for admin and staff: leads.view_all sees everyone's leads, others their own + unassigned.
    // Leads = one row per person who enquired; All Enquiries (admin only) = one row per enquiry, with owner + SLA.
    group: 'Lead Management',
    items: [
      { href: '/employee/contacts', label: 'Leads', icon: 'contact', perm: 'leads.view', badge: 'leads' },
      { href: '/admin/leads', label: 'All Enquiries', icon: 'inbox', perm: 'leads.view_all' },
      { href: '/employee/tasks', label: 'Tasks & Track', icon: 'tasks', perm: null },
      { href: '/employee/koko-leads', label: 'Koko chat leads', icon: 'chat', perm: 'leads.view', badge: 'koko' },
      { href: '/employee/internal-leads', label: 'Internal leads', icon: 'userPlus', perm: 'leads.view', badge: 'internal' },
    ],
  },
  {
    group: 'Dashboard',
    items: [{ href: '/admin/dashboard', label: 'Admin overview', icon: 'home', perm: 'staff.approve' }],
  },
  {
    group: 'Employees',
    items: [
      { href: '/admin/approvals', label: 'All approvals', icon: 'check', perm: APPROVE_PERMS, badge: 'approvals' },
      { href: '/admin/users', label: 'Manage employees', icon: 'users', perm: 'staff.approve' },
      { href: '/admin/team-attendance', label: 'Attendance', icon: 'clock', perm: 'attendance.manage' },
      { href: '/admin/monitoring', label: 'Employee Monitoring', icon: 'history', perm: ['monitoring.view', 'monitoring.approve'], badge: 'monitoring' },
      { href: '/admin/holidays', label: 'Holidays', icon: 'calendar', perm: 'calendar.edit' },
    ],
  },
  {
    group: 'Order Boards & Assigning',
    items: [
      { href: '/admin/order-boards', label: 'All order boards', icon: 'board', perm: 'boards.manage' },
      { href: '/admin/auto-assign', label: 'Lead auto-assign', icon: 'shuffle', perm: 'assign.manage' },
      { href: '/admin/client-schedulers', label: 'Client Schedulers', icon: 'layers', perm: 'assign.manage' },
    ],
  },
  {
    group: 'Global Site',
    items: [
      { href: '/admin/products', label: 'All Products', icon: 'box', perm: 'catalog.edit' },
      { href: '/admin/website', label: 'SEO & Partners', icon: 'globe', perm: ['content.edit', 'leads.view_all'] },
      { href: '/admin/website-builder', label: 'Website builder', icon: 'layers', perm: 'website.layout' },
      { href: '/admin/koko', label: 'Manage KOKO', icon: 'chat', perm: 'content.edit' },
    ],
  },
  {
    group: 'Reports & settings',
    items: [
      { href: '/admin/analytics', label: 'Reports', icon: 'chart', perm: ['staff.approve', 'insights.view'] }, // tabs: Website insights, Business
      { href: '/admin/alerts', label: 'Alerts', icon: 'bell', perm: 'staff.approve' },
      { href: '/admin/complaints', label: 'Complaints', icon: 'info', perm: 'staff.approve' },
      { href: '/admin/audit', label: 'Activity log', icon: 'file', perm: 'audit.view' },
      { href: '/admin/settings', label: 'Manage settings', icon: 'settings', perm: 'staff.approve' },
      { href: '/admin/settings/roles', label: 'Roles', icon: 'users', perm: 'roles.manage' },
    ],
  },
];
const DEFAULT_ORDER = NAV.map((g) => g.group);

/** May this person open this page? An admin page needs the same permission as its sidebar link (the longest
 *  link the path starts with), so someone without it is sent away instead of seeing an empty admin frame
 *  (TC-SHELL-03, TC-KADM-05, TC-SET-11). /employee pages and admin pages with no link: yes (the API still
 *  checks every request). */
export function mayOpen(path: string, mine: string[]): boolean {
  const p = path.replace(/^\/[a-z]{2}(?=\/admin(\/|$))/, ''); // a locale prefix (/en/admin/...)
  if (!/^\/admin(\/|$)/.test(p)) return true;
  const item = NAV.flatMap((g) => g.items)
    .filter((n) => p === n.href || p.startsWith(n.href + '/'))
    .sort((a, b) => b.href.length - a.href.length)[0];
  return !item || allowed(item.perm, mine);
}

/** The groups and links this person sees: allowed by permission and in an area that is on for them.
 * A group with no links left is left out. */
export function navFor(me: Pick<Me, 'permissions' | 'modules'>): NavGroup[] {
  return NAV.map((g) => ({ ...g, items: g.items.filter((n) => allowed(n.perm, me.permissions) && canSee(me, areaOfPath(n.href))) }))
    .filter((g) => g.items.length > 0);
}

// Remembered in this browser. Read/write can fail (private mode, blocked storage): then nothing is
// remembered and the defaults are used.
const ORDER_KEY = 'kjs_nav_order';
const OPEN_KEY = 'kjs_nav_open';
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
const ALL_HREFS = (): string[] => NAV.flatMap((g) => g.items.map((n) => n.href));
const isActive = (pathname: string, href: string) =>
  startsAt(pathname, href) && !ALL_HREFS().some((h) => h.length > href.length && startsAt(pathname, h));

export default function SidebarNav({ me, pathname, onNavigate }: { me: Me; pathname: string; onNavigate: () => void }) {
  const u = useUpdates(me.id);
  const monitoring = useMonitorCount();
  // null in a section = not this person's (no permission, or the area is switched off): no badge
  const countOf = (n: NavItem): number => {
    if (n.badge === 'monitoring') return monitoring ?? 0;
    if (!u || !n.badge) return 0;
    if (n.badge === 'approvals') return u.approvals ?? 0;
    if (n.badge === 'chat') return u.chat ?? 0;
    if (!u.leads) return 0;
    return n.badge === 'leads' ? u.leads.all : u.leads[n.badge];
  };
  const visible = navFor(me);
  const many = visible.length > 1; // one group (most staff): a plain list, no headers to open or drag

  const [order, setOrder] = useState<string[]>(() => {
    const saved = load<unknown>(ORDER_KEY, DEFAULT_ORDER);
    return Array.isArray(saved) ? saved.filter((x): x is string => typeof x === 'string') : DEFAULT_ORDER; // edited by hand: ignore
  });
  // Open or closed per group. Not chosen yet: only the group of the page you are on is open.
  const [open, setOpen] = useState<Record<string, boolean>>(() => {
    const saved = load<unknown>(OPEN_KEY, {});
    return saved && typeof saved === 'object' && !Array.isArray(saved) ? (saved as Record<string, boolean>) : {};
  });
  const groups = sortByOrder(visible.map((g) => g.group), order, DEFAULT_ORDER).map((n) => visible.find((g) => g.group === n)!);
  const activeGroup = visible.find((g) => g.items.some((n) => isActive(pathname, n.href)))?.group;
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

  // ----- Reordering -----
  const [dragging, setDragging] = useState<string | null>(null);
  const [said, setSaid] = useState(''); // read out by screen readers after a move
  const orderNow = useRef(groups.map((g) => g.group));
  orderNow.current = groups.map((g) => g.group);

  /** Puts group `g` at place `to` among the groups you can see; the full order (incl. groups you can't
   * see) is kept, so another account in this browser doesn't lose its own places. */
  function moveTo(g: string, to: number) {
    const next = moveGroup(orderNow.current, order, DEFAULT_ORDER, g, to);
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
  function resetOrder() {
    setOrder(DEFAULT_ORDER);
    save(ORDER_KEY, DEFAULT_ORDER);
    setSaid('Groups are back in the first order.');
  }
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
                <button
                  type="button"
                  onClick={() => toggle(g.group)}
                  aria-expanded={shown}
                  aria-controls={listId}
                  className="flex flex-1 items-center gap-2 rounded-md py-2 pl-1 pr-2 text-left text-[11px] font-bold uppercase tracking-widest text-[#d93030] hover:bg-white/5 hover:brightness-125"
                >
                  {/* Small bar before the group name, same colour as the name */}
                  <span aria-hidden className="h-3 w-[3px] shrink-0 rounded-full bg-[#d93030]" />
                  <span className="flex-1">{g.group}</span>
                  {/* Closed: the count still shows on the group, so nothing waiting gets hidden */}
                  {!shown && waiting > 0 && (
                    <span className="min-w-[20px] rounded-full bg-gold px-1.5 text-center text-[11px] font-bold normal-case leading-5 tracking-normal text-ink">
                      {waiting > 99 ? '99+' : waiting}
                      <span className="sr-only"> waiting</span>
                    </span>
                  )}
                  <Icon name="chevron" className={`h-4 w-4 transition-transform duration-200 motion-reduce:transition-none ${shown ? 'rotate-180' : ''}`} />
                </button>
              </div>
            )}
            {shown && (
              <div id={listId} className={`space-y-0.5 pb-2 ${many ? 'animate-in fade-in slide-in-from-top-1 duration-150 motion-reduce:animate-none' : ''}`}>
                {g.items.map((n) => {
                  const active = isActive(pathname, n.href);
                  const count = countOf(n);
                  return (
                    <Link
                      key={n.href}
                      href={n.href}
                      aria-current={active ? 'page' : undefined}
                      onClick={onNavigate}
                      // Active link: a light lavender background and a lavender bar on its left edge
                      className={`relative flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${active ? 'bg-[#d8c1e1]/10 font-semibold text-white before:absolute before:inset-y-1.5 before:left-0 before:w-1 before:rounded-full before:bg-[#d8c1e1]' : 'text-[#D6D3D1] hover:bg-white/5 hover:text-white'}`}
                    >
                      <Icon name={n.icon} className={`h-[18px] w-[18px] shrink-0 ${active ? 'text-[#d8c1e1]' : 'text-stone-500'}`} />
                      {/* Long names wrap: "Employee Monitoring" with its count does not fit on one line */}
                      <span className="min-w-0 flex-1 leading-tight">{n.label}</span>
                      {count > 0 && (
                        <span className="min-w-[20px] rounded-full bg-gold px-1.5 text-center text-[11px] font-bold leading-5 text-ink">
                          {count > 99 ? '99+' : count}
                          <span className="sr-only">{n.badge === 'chat' ? ' unread' : n.badge === 'approvals' || n.badge === 'monitoring' ? ' waiting' : ' new'}</span>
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
      {custom && (
        <button type="button" onClick={resetOrder} className="mt-2 w-full rounded px-3 py-1 text-left text-xs text-stone-500 underline hover:text-stone-300">
          Reset order
        </button>
      )}
      <p aria-live="polite" className="sr-only">{said}</p>
    </nav>
  );
}
