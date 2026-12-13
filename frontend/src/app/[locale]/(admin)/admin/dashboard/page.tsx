'use client';
// Screen 09: real numbers + approve new staff with per-person permissions (D5).
// Computer (1024 px and up): the numbers, the sign-ups waiting (with an "All approvals" button) and the staff list;
// a staff name opens that person's day in Employee Monitoring. Phone and tablet (also an opened fold phone): two
// buttons, Approvals and Staff, then the numbers; each button opens its panel. A panel is in the address
// (?open=approvals / ?open=staff), so a reload and the back button work; its × goes back to the dashboard.
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import ApproveCard, { type Perm, type StaffUser as User } from '@/features/approvals/ApproveCard';
import ApprovalsInbox from '@/features/approvals/ApprovalsInbox';
import { useOnUpdate, useUpdates } from '@/shared/lib/updates';
import { withFrom } from '@/shared/lib/safe-url';
import { useMe } from '@/shared/lib/me';
import { useToast } from '@/shared/ui/Toast';
import Panel from '@/shared/ui/ClosablePanel';
import StatTile from '@/shared/ui/StatTile';
import { buttonClass, Card, Chip, EmptyState } from '@/shared/ui/ui';
import { Icon, type IconName } from '@/shared/ui/icons';
import { api } from '@/shared/lib/api';
import { canSee } from '@/shared/lib/modules';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { can, fullAccess, mayOpenDay } from '@/shared/lib/can';
import { personLink } from '@/features/monitoring/person';
import { ago, needsYou } from '@/shared/lib/needs-you';
import { actionWords } from '@/shared/lib/plain-words';
import { useNow } from '@/shared/lib/now';

type Stats = {
  // null: this person can't see every lead (no leads.view_all), so the lead tiles are hidden
  leads_total: number | null; leads_people?: number | null; leads_overdue?: number | null; leads_new: number | null; leads_this_week: number | null; leads_last_week: number | null;
  // null: All Products is switched off (config/modules.ini)
  staff_pending: number; staff_active: number; products: number | null; categories: number | null;
};

/** "Good morning" / "Good afternoon" / "Good evening" by the time in India (where the team works). */
function greeting() {
  const h = Number(new Date().toLocaleString('en-GB', { hour: '2-digit', hour12: false, timeZone: 'Asia/Kolkata' }));
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}

/** "Tuesday, 3 November" in India time. */
function todayLong() {
  return new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Kolkata' });
}

/** "3 people" / "1 person", "5 new leads" / "1 new lead". */
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

const HERE = '/admin/dashboard';

// useSearchParams needs a Suspense boundary
export default function AdminDashboardPage() {
  return <Suspense fallback={<Loading />}><AdminDashboard /></Suspense>;
}

/** A computer-sized screen (Tailwind's lg, 1024 px), kept up to date when the window is resized. */
function useWide() {
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const q = window.matchMedia('(min-width: 1024px)');
    setWide(q.matches);
    const change = () => setWide(q.matches);
    q.addEventListener('change', change);
    return () => q.removeEventListener('change', change);
  }, []);
  return wide;
}

function AdminDashboard() {
  const me = useMe();
  const wide = useWide();
  const open = useSearchParams().get('open'); // 'approvals' | 'staff' | anything else = no panel
  const router = useRouter();
  const updates = useUpdates(me.id);
  const [stats, setStats] = useState<Stats | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  // Roles (Settings > Roles) by id: the Role column's name and what the role gives (area off / older API: none)
  const [roleById, setRoleById] = useState<Map<number, { name: string; permissions: string[] }>>(new Map());
  // Plain true / false as the effect's inputs: `me` may be a new object on every render (no repeated requests)
  const wantRoles = canSee(me, 'roles') && can(me, 'staff.approve');
  useEffect(() => {
    if (!wantRoles) return;
    api<{ id: number; name: string; permissions: string[] }[]>('/admin/roles').then((r) => setRoleById(new Map(r.map((x) => [x.id, x])))).catch(() => {});
  }, [wantRoles]);
  const [perms, setPerms] = useState<Perm[]>([]);
  const [error, setError] = useState<unknown>(null);

  const toastFn = useToast();
  const toast = useRef(toastFn); // a ref: `load` never changes because of it (it runs from effects)
  toast.current = toastFn;
  const latest = useRef(0); // only the newest answer counts: an older one can't bring back a decided sign-up
  const shown = useRef(false); // numbers are on screen: a failed refresh keeps them (a short note, not an error page)
  const load = useCallback(async () => {
    const mine = ++latest.current;
    if (!shown.current) setError(null);
    try {
      const [s, u, p] = await Promise.all([api<Stats>('/admin/stats'), api<User[]>('/admin/users'), api<Perm[]>('/admin/permissions')]);
      if (mine !== latest.current) return;
      setStats(s);
      setUsers(u);
      setPerms(p);
      shown.current = true;
    } catch (e) {
      if (mine !== latest.current) return;
      if (shown.current) toast.current('Could not refresh the numbers. Showing the last ones.');
      else setError(e);
    }
  }, []);
  // Loaded when the dashboard (or the Staff panel) is on screen, and again on coming back from the approvals panel.
  // Not behind the approvals panel: it loads its own lists.
  const behindPanel = open === 'approvals';
  useEffect(() => {
    if (!behindPanel) load();
  }, [load, behindPanel]);
  // Something new is waiting, or someone else decided: the sign-up cards and numbers follow (as the inbox does)
  useOnUpdate(me.id, (u) => u.approvals, () => {
    if (!behindPanel) load();
  });

  // Back to the dashboard (always the dashboard, however the panel was opened); it reloads as it comes back
  const close = () => router.replace(HERE);
  // The approvals panel loads its own lists: it doesn't wait for (or fail with) the dashboard's numbers
  if (open === 'approvals') return <Panel label="All approvals" onClose={close}><ApprovalsInbox /></Panel>;

  if (error) return <LoadError error={error} onRetry={load} />;
  if (!stats) return <Loading />;

  // Everything waiting for this person's yes / no (sign-ups, missed punches, file deletes: what All approvals lists),
  // the same number as the approvals count; the sign-ups alone until the first 30-second check answers.
  const waiting = updates?.approvals ?? stats.staff_pending;
  // A staff name opens that person's day, only where the server would show it: monitoring on, monitoring.view, and
  // full access or the person reports to this viewer (canSeeDay); not a pending or rejected sign-up. Anyone else's
  // name stays plain text.
  // (mayOpenDay: the same rule as Manage employees' names.)
  const personHref = (u: User, from: string) => mayOpenDay(me, u) ? withFrom(personLink(u.id), from) : null;

  const pending = users.filter((u) => u.status === 'pending');
  const others = users.filter((u) => u.status !== 'pending' && u.status !== 'rejected'); // rejected: in Approvals
  const staffTable = (from: string) => <StaffTable rows={others} me={me} roleById={roleById} perms={perms} personHref={personHref} from={from} />;
  if (open === 'staff') return (
    <Panel label="Staff" onClose={close}>
      <h1 className="text-2xl font-bold">Staff</h1>
      {staffTable(`${HERE}?open=staff`)}
    </Panel>
  );
  const showActivity = can(me, 'audit.view') && canSee(me, 'audit');
  // Links only to pages this person can open (the sidebar hides the others too)
  const leadsHref = ['leads.view', 'leads.view_all', 'leads.assign'].some((p) => can(me, p)) ? '/employee/leads' : '/employee/dashboard';

  // One short line under the greeting: what needs attention, or "all caught up"
  const todo = [
    waiting > 0 && `${plural(waiting, 'thing is', 'things are')} waiting for approval`,
    !!stats.leads_new && `${plural(stats.leads_new, 'new lead', 'new leads')} to look at`,
  ].filter(Boolean);
  const summary = todo.length ? `${todo.join(' and ')}.` : 'All caught up. Nothing needs you right now ✨';

  const actions: { label: string; href: string; icon: IconName; show: boolean }[] = [
    { label: 'Approve staff', href: '#approvals', icon: 'check', show: stats.staff_pending > 0 },
    { label: 'View new leads', href: leadsHref, icon: 'inbox', show: true },
    { label: 'Add product', href: '/admin/products', icon: 'plus', show: can(me, 'catalog.edit') && canSee(me, 'website_admin') },
  ];

  return (
    <div className="space-y-8">
      {/* Greeting: name, date, and what needs attention today */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-portal-muted">{todayLong()}</p>
          <h1 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-portal-ink md:text-[28px]">
            {greeting()}, {me.name.split(' ')[0]} <span aria-hidden>👋</span>
          </h1>
          <p className="mt-1 text-[15px] text-portal-text">{summary}</p>
        </div>
        <p className="flex items-center gap-2 text-xs text-slate-500">
          <span aria-hidden className="relative flex h-2.5 w-2.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75 motion-reduce:animate-none" />
            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500" />
          </span>
          Live numbers
        </p>
      </div>

      {/* Phone and tablet: the two ways in, then the numbers (the lists below are in these panels) */}
      <div className="grid grid-cols-2 gap-3 lg:hidden">
        <Link href={`${HERE}?open=approvals`} className="btn-dark justify-center py-3">
          Approvals{waiting > 0 ? ` (${waiting})` : ''}
        </Link>
        <Link href={`${HERE}?open=staff`} className="btn-dark justify-center py-3">Staff</Link>
      </div>

      {/* Quick actions (computer): the things an admin does most, one click away */}
      <div className="hidden flex-wrap gap-2 lg:flex">
        {actions.filter((a) => a.show).map((a, i) => (
          <Link key={a.label} href={a.href} className={buttonClass(i === 0 ? 'primary' : 'outline')}>
            <Icon name={a.icon} className="h-4 w-4" />
            {a.label}
          </Link>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        {stats.leads_total !== null && (
          <>
            <StatTile label="New leads" value={stats.leads_new ?? 0} icon="inbox" tone="blue" href={leadsHref} alert={!!stats.leads_new} hint="Not contacted yet" />
            <StatTile label="Leads this week" value={stats.leads_this_week ?? 0} icon="chart" tone="violet" href={leadsHref}
              trend={{ now: stats.leads_this_week ?? 0, before: stats.leads_last_week ?? 0 }} />
            {/* Enquiries, not people: the Leads page lists people (same phone or email = one), so say both */}
            <StatTile label="All enquiries" value={stats.leads_total} icon="list" tone="slate" href={leadsHref}
              hint={stats.leads_people ? `From ${plural(stats.leads_people, 'person', 'people')}${stats.leads_total > 5000 ? ' (newest 5000)' : ', since the start'}` : 'Since the start'} />
          </>
        )}
        <StatTile label="Waiting for approval" value={waiting} icon="clock" tone="gold" href={`${HERE}?open=approvals`}
          alert={waiting > 0} hint={waiting ? 'Things waiting for you' : 'Nothing waiting'} />
        <StatTile label="Active staff" value={stats.staff_active} icon="users" tone="green" href={`${HERE}?open=staff`} hint="Approved accounts" />
        {stats.products !== null && (
          <StatTile label="Products" value={stats.products} icon="box" tone="gold" href="/admin/products"
            hint={plural(stats.categories ?? 0, 'category', 'categories')} />
        )}
      </div>

      {/* Computer: what needs this person, and the latest changes. Not drawn at all on a phone (it keeps today's
          layout), so a phone asks the server nothing for them. */}
      {wide && (
        <div className={`grid gap-4 ${showActivity ? 'grid-cols-2' : ''}`}>
          <NeedsYou waiting={waiting} newLeads={stats.leads_new} overdue={stats.leads_overdue ?? null} leadsHref={leadsHref} />
          {showActivity && <RecentActivity />}
        </div>
      )}

      {/* Computer: the lists, each in a white box with a heading row */}
      <section id="approvals" className="hidden scroll-mt-6 space-y-3 rounded-2xl border border-portal-line bg-portal-card p-5 shadow-portal lg:block">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-portal-ink">Waiting for approval ({pending.length})</h2>
            <p className="text-[13px] text-portal-muted">New sign-ups. Missed punches and file deletes are in All approvals.</p>
          </div>
          <Link href={`${HERE}?open=approvals`} className={buttonClass('dark', 'sm')}>All approvals</Link>
        </div>
        {pending.length === 0 && <EmptyState tone="done" title="All caught up!" text="No one is waiting for approval. New sign-ups will show here." />}
        {pending.map((u) => <ApproveCard key={u.id} user={u} perms={perms} onDone={load} />)}
      </section>

      <section id="staff" className="hidden scroll-mt-6 space-y-3 lg:block">
        <h2 className="text-base font-bold text-portal-ink">Staff ({others.length})</h2>
        {staffTable(HERE)}
      </section>
    </div>
  );
}

/** "Needs you": overdue leads, approvals waiting, new leads not contacted, most urgent first (shared/lib/needs-you).
 * The counts come with the overview's numbers (/admin/stats), so they refresh with them; null (may not see every
 * lead) is left out, never shown as 0. */
function NeedsYou({ waiting, newLeads, overdue, leadsHref }: { waiting: number; newLeads: number | null; overdue: number | null; leadsHref: string }) {
  const items = needsYou({ overdueLeads: overdue, approvals: waiting, newLeads },
    { leads: leadsHref, approvals: `${HERE}?open=approvals` });
  const dot = { bad: 'bg-red-500', warn: 'bg-amber-500', info: 'bg-sky-500' } as const;
  return (
    <Card title="Needs you" sub="What is waiting, most urgent first">
      {items.length === 0 ? <p className="text-sm text-portal-muted">Nothing needs you right now.</p> : (
        <ul className="divide-y divide-portal-line-soft">
          {items.map((i) => (
            <li key={i.key}>
              <Link href={i.href} className="flex items-center gap-3 rounded-lg px-1 py-2.5 text-sm text-portal-text hover:bg-portal-bg">
                <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${dot[i.tone]}`} />
                <b className="font-display text-base text-portal-ink">{i.count}{i.more ? '+' : ''}</b>
                <span className="flex-1">{i.label}</span>
                <span aria-hidden className="text-portal-muted">›</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

type AuditRow = { id: number; at: string; actor_label: string; action: string };

/** The latest changes (the Activity log's newest), in plain words. A failed load hides the box's list, not the page. */
function RecentActivity() {
  const [rows, setRows] = useState<AuditRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    api<AuditRow[]>('/admin/audit?limit=6').then(setRows).catch(() => setFailed(true));
  }, []);
  const now = useNow(60_000); // "5 min ago" moves on every minute
  return (
    <Card title="Recent activity" action={<Link href="/admin/audit" className="text-[13px] font-semibold text-portal-gold-text hover:underline">Activity log ›</Link>}>
      {failed ? <p className="text-sm text-portal-muted">Could not load the latest changes.</p>
        : rows === null ? <Loading />
        : rows.length === 0 ? <p className="text-sm text-portal-muted">Nothing logged yet.</p> : (
          <ol className="space-y-2.5">
            {rows.map((r) => (
              <li key={r.id} className="flex gap-3 text-sm">
                <span aria-hidden className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-portal-gold" />
                <div className="min-w-0 flex-1">
                  <p className="text-portal-ink"><b className="font-semibold">{r.actor_label}</b> · {actionWords(r.action)}</p>
                  <p className="text-xs text-portal-muted"><time dateTime={r.at}>{ago(r.at, now)}</time></p>
                </div>
              </li>
            ))}
          </ol>
        )}
    </Card>
  );
}

type RoleInfo = Map<number, { name: string; permissions: string[] }>;

const STATUS_TONE: Record<string, 'ok' | 'bad' | 'warn' | 'plain'> = { active: 'ok', disabled: 'bad', pending: 'warn' };

/** Approved staff: name (opens their day when the viewer may see monitoring), email, role, permissions, status.
 * Permissions in plain words ("See all leads"), from the server's list; a code it doesn't know stays as it is. */
function StaffTable({ rows, me, roleById, perms, personHref, from }: {
  rows: User[]; me: ReturnType<typeof useMe>; roleById: RoleInfo; perms: Perm[];
  personHref: (u: User, from: string) => string | null; from: string;
}) {
  const word = new Map(perms.map((p) => [p.key, p.label]));
  return (
    <div className="overflow-x-auto rounded-2xl border border-portal-line bg-portal-card shadow-portal">
      <table className="w-full text-sm text-portal-text">
        <thead className="border-b border-portal-line bg-[#fafbfc] text-left text-[11px] uppercase tracking-[0.06em] text-portal-muted">
          <tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Email</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Permissions</th><th className="px-4 py-3">Status</th><th className="px-4 py-3"><span className="sr-only">Edit</span></th></tr>
        </thead>
        <tbody className="divide-y divide-portal-line-soft">
          {rows.map((u) => (
            <tr key={u.id} className="transition-colors hover:bg-[#fafbfd]">
              <td className="px-4 py-3 font-semibold text-portal-ink">
                {(() => {
                  const href = personHref(u, from);
                  return href ? <Link href={href} className="underline-offset-2 hover:underline">{u.name}</Link> : u.name;
                })()}
              </td>
              <td className="px-4 py-3">{u.email}</td>
              <td className="px-4 py-3">{(u.role_id != null && roleById.get(u.role_id)?.name) || u.role}</td>
              {/* what the role gives plus their own extras (since roles, `permissions` are only the extras) */}
              {/* One permission per line: some names have commas of their own ("Edit website text, offers and …") */}
              <td className="min-w-[14rem] px-4 py-3 text-xs text-portal-muted">{u.role === 'admin' ? 'Everything' : (
                <ul className="space-y-0.5">
                  {[...new Set([...(u.role_id != null ? roleById.get(u.role_id)?.permissions ?? [] : []), ...u.permissions])].map((k) => <li key={k}>{word.get(k) ?? k}</li>)}
                </ul>
              )}</td>
              <td className="px-4 py-3"><Chip tone={STATUS_TONE[u.status] ?? 'plain'}><span className="capitalize">{u.status}</span></Chip></td>
              <td className="px-4 py-3 text-right">
                {/* Staff are managed in one place: Manage employees (edit, permissions, disable / enable) */}
                {fullAccess(me) && u.id !== me.id && (
                  <Link href={`/admin/users/${u.id}`} className="text-xs font-semibold text-portal-gold-text hover:underline">Edit<span className="sr-only"> {u.name}</span></Link>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
