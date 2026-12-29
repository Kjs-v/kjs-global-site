// The portal's menu (NAV) and who may open which admin page (PAGES), kept apart on purpose: the menu only decides
// which links are SHOWN; PAGES decides who may OPEN a page. So a page can leave the menu (it opens from a button
// or a notification instead) without becoming open to everyone. The API still checks every request: this is for
// people, so nobody lands on an empty admin page (TC-SHELL-03, TC-KADM-05, TC-SET-11).
import type { Me } from '@/shared/lib/api';
import { areaOfPath, canSee } from '@/shared/lib/modules';
import type { IconName } from '@/shared/ui/icons';

/** null = every staff member; a list = any one of them. */
export type Perm = string | string[] | null;
// `badge` = the link shows a count from the portal's 30-second check (shared/lib/updates.ts): unread chat messages,
// or new (not yet contacted) leads: all, Koko's, internal. `monitoring` = unlock requests waiting and open alerts
// (features/monitoring/monitoring.ts). (Approvals has no menu link: its count is on the dashboard and Today.)
export type Badge = 'chat' | 'leads' | 'koko' | 'internal' | 'monitoring';
/** A tab inside a page group (Employees: People · Team · Monitoring): its own page, permission and count. */
export type Tab = { href: string; label: string; perm: Perm; badge?: Badge; alone?: string; icon?: IconName };
// `alone` / `icon`: the menu link's name and icon when this is the only tab open to the person (default: the tab's
// label, the link's icon)
/** `tabs`: one menu link for several pages. It opens the first tab this person may open, and stays lit on all of them. */
export type NavItem = { href: string; label: string; icon: IconName; perm: Perm; badge?: Badge; tabs?: Tab[]; needsBoard?: boolean };
// `needsBoard`: shown only to someone with an order board (useNoBoards.ts); the page itself still opens for everyone
export type NavGroup = { group: string; items: NavItem[] };

export const allowed = (perm: Perm, mine: readonly string[]) =>
  perm === null || (Array.isArray(perm) ? perm.some((p) => mine.includes(p)) : mine.includes(perm));

const APPROVE_PERMS = ['staff.approve', 'attendance.manage', 'files.approve', 'leave.approve_hr'];
const LEAVE_PERMS = ['leave.approve_hr', 'leave.manage', 'leave.adjust'];
const MONITORING_PERMS = ['monitoring.view', 'monitoring.approve'];
/** Who reads the Leads page: works leads, sees them all, or gives them out (leads.assign may come alone). */
const LEAD_PERMS = ['leads.view', 'leads.view_all', 'leads.assign'];
/** Lead harvesting (the lead platform inside the portal): reading is enough to open it. */
const HARVEST_PERMS = ['harvest.view'];
/** The Lead finder pages (features/leadHarvest/views.ts): [address part, tab name, icon]. One menu link opens them,
 *  as tabs at the top (HARVEST_TABS). Prospects holds the lead lists and the review queue, Search tasks the block list
 *  and fair contacts. */
const HARVEST_VIEWS: [string, string, IconName][] = [
  ['prospects', 'Prospects', 'contact'], ['tasks', 'Search tasks', 'search'], ['reports', 'Reports', 'chart'], ['agent', 'Agent', 'settings'],
];

/** Who may open each admin page: the start of its path and the permission it needs. A page's sub-pages
 *  (/admin/users/12) follow it; the longest match wins (/admin/settings/roles, not /admin/settings).
 *  An /admin page with NO rule here is refused, so a new admin page must be added (a test checks every page). */
export const PAGES: { path: string; perm: Perm }[] = [
  { path: '/admin/dashboard', perm: 'staff.approve' },
  { path: '/admin/approvals', perm: APPROVE_PERMS },
  { path: '/admin/users', perm: 'staff.approve' },
  { path: '/admin/team-attendance', perm: 'attendance.manage' },
  { path: '/admin/monitoring', perm: MONITORING_PERMS },
  { path: '/admin/people', perm: ['people.view', 'people.manage'] },
  { path: '/admin/holidays', perm: 'calendar.edit' },
  { path: '/admin/leave', perm: LEAVE_PERMS },
  // Old lead lists (13 Dec): they only send people to /employee/leads, so anyone who works leads may open them
  { path: '/admin/leads', perm: LEAD_PERMS },
  { path: '/admin/leads-hub', perm: LEAD_PERMS },
  { path: '/admin/lead-harvest', perm: HARVEST_PERMS }, // opens Prospects
  ...HARVEST_VIEWS.map(([v]) => ({ path: `/admin/lead-harvest/${v}`, perm: HARVEST_PERMS })),
  { path: '/admin/order-boards', perm: 'boards.manage' },
  { path: '/admin/auto-assign', perm: 'assign.manage' },
  { path: '/admin/products', perm: 'catalog.edit' },
  { path: '/admin/website', perm: ['content.edit', 'leads.view_all'] },
  { path: '/admin/website-builder', perm: 'website.layout' },
  { path: '/admin/koko', perm: 'content.edit' },
  { path: '/admin/analytics', perm: ['staff.approve', 'insights.view'] },
  { path: '/admin/alerts', perm: 'staff.approve' },
  { path: '/admin/complaints', perm: 'staff.approve' },
  { path: '/admin/audit', perm: 'audit.view' },
  { path: '/admin/settings', perm: 'staff.approve' },
  { path: '/admin/settings/roles', perm: 'roles.manage' },
  { path: '/admin/settings/jobs', perm: 'jobs.manage' },
  { path: '/admin/settings/protected', perm: 'roles.manage' },
  { path: '/admin/ticket-settings', perm: 'tickets.manage' },
  { path: '/admin/bot', perm: 'bot.manage' }, // Manage KJS Bot (super admin)
  { path: '/admin/announcements', perm: 'announcements.send' }, // to all staff (super admin, and whoever they give it to)
  { path: '/admin/screen', perm: 'screen.manage' }, // Manage dashboard: the office TV (super admin)
];

const permOf = (path: string): Perm | undefined => PAGES.find((p) => p.path === path)?.perm;
/** A menu link to an admin page needs what the page needs (one place to change it). */
const page = (path: string): Perm => {
  const p = permOf(path);
  if (p === undefined) throw new Error(`nav.ts: no PAGES rule for ${path}`);
  return p;
};

export const ATTENDANCE_TABS: Tab[] = [
  { href: '/employee/attendance', label: 'Mine', perm: null, alone: 'Attendance' },
  { href: '/admin/team-attendance', label: 'Team', perm: page('/admin/team-attendance'), alone: 'Attendance' },
  { href: '/employee/meetings', label: 'Meetings', perm: null, alone: 'Meetings' }, // the meetings area decides
];

// Employees (Vineet, 7 Dec): one home for everything about staff. People = Manage employees; Team = the Employees
// window (lists, trees, absent today, birthdays, Manage); Monitoring = Employee Monitoring, with its count.
export const EMPLOYEE_TABS: Tab[] = [
  { href: '/admin/users', label: 'People', perm: page('/admin/users'), alone: 'Employees' },
  { href: '/admin/people', label: 'Team', perm: page('/admin/people'), alone: 'Employees' },
  { href: '/admin/monitoring', label: 'Monitoring', perm: page('/admin/monitoring'), badge: 'monitoring', alone: 'Employee Monitoring', icon: 'history' },
];

// Lead finder (Kunal, 23 Dec): one page with four tabs, Prospects · Search tasks · Reports · Agent. Inside them, more
// tabs (features/leadHarvest/views.ts): the four lead lists under Prospects; block list and fair contacts under Search tasks.
export const HARVEST_TABS: Tab[] = HARVEST_VIEWS.map(([v, label, icon]) => {
  const href = `/admin/lead-harvest/${v}`;
  return { href, label, perm: page(href), icon, alone: 'Lead finder' };
});

/** A link with tabs needs what any one of its tabs needs (null if a tab is open to everyone). */
function anyOf(tabs: Tab[]): Perm {
  if (tabs.some((t) => t.perm === null)) return null;
  return [...new Set(tabs.flatMap((t) => (Array.isArray(t.perm) ? t.perm : [t.perm as string])))];
}

// One menu for everyone; each link names the permission it needs. A link of a portal area switched off for this
// person (config/modules.ini, shared/lib/modules.ts: found from the link itself) is hidden too.
export const NAV: NavGroup[] = [
  {
    group: 'My work',
    items: [
      { href: '/employee/dashboard', label: 'Today', icon: 'sun', perm: null },
      { href: '/employee/chat', label: 'Chat', icon: 'chat', perm: null, badge: 'chat' },
      { href: '/employee/attendance', label: 'Attendance', icon: 'clock', perm: anyOf(ATTENDANCE_TABS), tabs: ATTENDANCE_TABS },
      { href: '/employee/batches', label: 'My batches', icon: 'layers', perm: 'leads.view' }, // who may be given records (assign can_receive)
      { href: '/employee/order-boards', label: 'My order boards', icon: 'board', perm: null, needsBoard: true },
      // Not in the menu (admin plan, 7 Dec): My activity opens on Today; Profile from your name (top right, or the
      // card at the bottom of this menu).
    ],
  },
  {
    // Same pages for admin and staff: leads.view_all sees everyone's leads, others their own + unassigned.
    // Lead & Task: Leads is one page since 13 Dec (Vineet): every buyer, Website / Koko / Internal as a filter.
    group: 'Lead & Task',
    items: [
      // perm: any of its tabs' (navFor checks each tab; this only says the link needs at least one)
      { href: '/employee/leads', label: 'Leads', icon: 'contact', perm: LEAD_PERMS, badge: 'leads' },
      { href: '/employee/tasks', label: 'Tasks & Track', icon: 'tasks', perm: null },
    ],
  },
  {
    // The lead platform inside the portal (23 Dec): one link, its four pages as tabs at the top (HARVEST_TABS). Its own
    // group, so Lead & Task stays Leads + Tasks & Track
    group: 'Lead finder',
    items: [{ href: '/admin/lead-harvest/prospects', label: 'Lead finder', icon: 'search', perm: anyOf(HARVEST_TABS), tabs: HARVEST_TABS }],
  },
  {
    group: 'Dashboard',
    items: [{ href: '/admin/dashboard', label: 'Admin overview', icon: 'home', perm: page('/admin/dashboard') }],
  },
  {
    group: 'Employees',
    items: [
      // All approvals is not in the menu (admin plan, 7 Dec): it opens from the dashboard's button, the approval
      // notifications, and Today's Approvals button (for people who approve but can't open the dashboard).
      // Employees: People · Team · Monitoring (EMPLOYEE_TABS); the team's attendance is a tab of Attendance (My work)
      { href: '/admin/users', label: 'Employees', icon: 'users', perm: anyOf(EMPLOYEE_TABS), badge: 'monitoring', tabs: EMPLOYEE_TABS },
      // Shown from the pilot on (leave = admin): HR sets the types and policies before staff see any balance
      { href: '/admin/leave', label: 'Leave', icon: 'calendar', perm: page('/admin/leave') },
      { href: '/admin/holidays', label: 'Holidays', icon: 'calendar', perm: page('/admin/holidays') },
    ],
  },
  {
    group: 'Order Boards & Assigning',
    items: [
      { href: '/admin/order-boards', label: 'All order boards', icon: 'board', perm: page('/admin/order-boards') },
      { href: '/admin/auto-assign', label: 'Lead auto-assign', icon: 'shuffle', perm: page('/admin/auto-assign') },
    ],
  },
  {
    group: 'Global Site',
    items: [
      { href: '/admin/products', label: 'All Products', icon: 'box', perm: page('/admin/products') },
      { href: '/admin/website', label: 'SEO & Partners', icon: 'globe', perm: page('/admin/website') },
      { href: '/admin/website-builder', label: 'Website builder', icon: 'layers', perm: page('/admin/website-builder') },
      { href: '/admin/koko', label: 'Manage KOKO', icon: 'chat', perm: page('/admin/koko') },
    ],
  },
  {
    group: 'Reports & settings',
    items: [
      { href: '/admin/analytics', label: 'Reports', icon: 'chart', perm: page('/admin/analytics') }, // tabs: Website insights, Business
      { href: '/admin/alerts', label: 'Alerts', icon: 'bell', perm: page('/admin/alerts') },
      { href: '/admin/audit', label: 'Activity log', icon: 'file', perm: page('/admin/audit') },
      { href: '/admin/settings', label: 'Manage settings', icon: 'settings', perm: page('/admin/settings') },
      { href: '/admin/settings/roles', label: 'Roles', icon: 'users', perm: page('/admin/settings/roles') },
      { href: '/admin/settings/jobs', label: 'Background jobs', icon: 'settings', perm: page('/admin/settings/jobs') },
      { href: '/admin/settings/protected', label: 'Protected permissions', icon: 'users', perm: page('/admin/settings/protected') },
      { href: '/admin/ticket-settings', label: 'Ticket settings', icon: 'tasks', perm: page('/admin/ticket-settings') },
      { href: '/admin/announcements', label: 'Announcements', icon: 'bell', perm: page('/admin/announcements') },
      { href: '/admin/bot', label: 'Manage KJS Bot', icon: 'chat', perm: page('/admin/bot') },
      { href: '/admin/screen', label: 'Manage dashboard', icon: 'chart', perm: page('/admin/screen') }, // the office TV
    ],
  },
];

/** Pages that left the menu (admin plan, 7 Dec): they open from buttons, names and notifications. On a computer
 *  they always show the × (shells/portal/CloseFrom.tsx), even without ?from=, so there is a way out. */
export const OFF_MENU = ['/admin/approvals', '/employee/monitoring', '/employee/me', '/employee/leave-approvals', '/employee/announcements'];

const under = (path: string, start: string) => path === start || path.startsWith(start + '/');

/** Where a × that means `path` really goes: there when this person may open it, else their start page (never a
 *  "not available" page; e.g. jobs.manage without staff.approve can't open Manage settings). */
export function backTarget(path: string, mine: readonly string[]): string {
  if (mayOpen(path, mine)) return path;
  return mayOpen('/admin/dashboard', mine) ? '/admin/dashboard' : '/employee/dashboard';
}

/** May this person open this page? /employee and other non-admin pages: yes (the API still checks every request).
 *  An admin page: its PAGES rule (the longest one the path starts with); no rule = no. */
export function mayOpen(path: string, mine: readonly string[]): boolean {
  // Any one segment before /admin (a locale: /en, /EN, /en-in, /zh-hant, /es-419) is taken off, so no prefix can
  // skip the check.
  const p = path.replace(/^\/[^/]+(?=\/admin(\/|$))/, '');
  if (!/^\/admin(\/|$)/.test(p)) return true;
  const rule = PAGES.filter((r) => under(p, r.path)).sort((a, b) => b.path.length - a.path.length)[0];
  return !!rule && allowed(rule.perm, mine);
}

/** Groups that were renamed: a browser's saved order and open / closed state keep their place under the new name. */
export const RENAMED_GROUPS: Record<string, string> = { 'Lead Management': 'Lead & Task', 'Lead harvesting': 'Lead finder' };

/** A saved group order with old names put under their new ones (a name saved twice is kept once, first place wins). */
export function renamedOrder(saved: string[]): string[] {
  const out: string[] = [];
  for (const g of saved) {
    const name = RENAMED_GROUPS[g] ?? g;
    if (!out.includes(name)) out.push(name);
  }
  return out;
}

/** Saved open / closed state with old group names put under their new ones (the new name's own value wins). */
export function renamedOpen(saved: Record<string, boolean>): Record<string, boolean> {
  const out: Record<string, boolean> = {};
  for (const [g, v] of Object.entries(saved)) if (RENAMED_GROUPS[g] && !(RENAMED_GROUPS[g] in saved)) out[RENAMED_GROUPS[g]] = v;
  for (const [g, v] of Object.entries(saved)) if (!RENAMED_GROUPS[g]) out[g] = v;
  return out;
}

/** The tabs this person may open (permission, and an area that is on for them). */
export function tabsFor(tabs: Tab[], me: Pick<Me, 'permissions' | 'modules'>): Tab[] {
  return tabs.filter((t) => allowed(t.perm, me.permissions) && canSee(me, areaOfPath(t.href)));
}

/** Every page a menu link stands for: its own, or all its tabs'. */
export const pagesOf = (n: NavItem): string[] => (n.tabs ? n.tabs.map((t) => t.href) : [n.href]);

/** The groups and links this person sees: allowed by permission and in an area that is on for them. A link with tabs
 * shows if any tab does, and opens the first one this person may open. A group with no links left is left out.
 * `noBoards`: this person has no order board, so My order boards is left out. */
export function navFor(me: Pick<Me, 'permissions' | 'modules' | 'limits'>, noBoards = false): NavGroup[] {
  return NAV.map((g) => ({
    ...g,
    items: g.items.flatMap((n) => {
      if (n.needsBoard && noBoards) return [];
      if (n.href === '/admin/leave' && !me.limits?.leave_setup) return [];
      if (n.tabs) {
        const mine = tabsFor(n.tabs, me);
        // One tab only: the link is named after it (`alone`, else its label, e.g. "All Enquiries") and shows its count
        const one = mine.length === 1;
        return allowed(n.perm, me.permissions) && mine.length
          ? [{
            ...n, href: mine[0].href, tabs: mine,
            label: one ? mine[0].alone ?? mine[0].label : n.label,
            icon: one ? mine[0].icon ?? n.icon : n.icon,
            // A count only from a tab this person has (no Monitoring tab: no monitoring count on the link)
            badge: one ? mine[0].badge : mine.some((t) => t.badge === n.badge) ? n.badge : undefined,
          }]
          : [];
      }
      return allowed(n.perm, me.permissions) && canSee(me, areaOfPath(n.href)) ? [n] : [];
    }),
  })).filter((g) => g.items.length > 0);
}

/** Where a group's heading name goes: its first link this person sees. Give it a group from navFor (permissions and
 *  switched-off areas already applied; a link with tabs already points at its first allowed tab). A group with no
 *  links (navFor drops those, but just in case): null, and the name only opens / closes the group. */
export const firstPage = (g: NavGroup): string | null => g.items[0]?.href ?? null;

/** Does this person get the Approvals button on Today? Yes if they approve something but can't open the admin
 *  dashboard (whose "All approvals" button is everyone else's way in, with the notifications). */
export function approvalsOnToday(mine: readonly string[]): boolean {
  return mayOpen('/admin/approvals', mine) && !mayOpen('/admin/dashboard', mine); // approvals' rule = any approval permission
}

/** The page's name for the browser tab: the menu link or tab whose address is the longest match. A tab is named with
 * its link ("Attendance: Mine", "Employees: Team"), and beats its link on a tie. null = no menu entry. */
export function pageName(path: string): string | null {
  let best: { len: number; label: string } | null = null;
  // `tab`: a tab wins a tie with its own link (both /admin/users: "People", not "Employees")
  const consider = (href: string, label: string, tab = false) => {
    const longer = !best || href.length > best.len || (tab && href.length === best.len);
    if ((path === href || path.startsWith(href + '/')) && longer) best = { len: href.length, label };
  };
  for (const g of NAV) for (const n of g.items) {
    consider(n.href, n.label);
    for (const t of n.tabs ?? []) consider(t.href, t.label === n.label ? t.label : `${n.label}: ${t.label}`, true);
  }
  return (best as { label: string } | null)?.label ?? null;
}
