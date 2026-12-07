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
import StatTile from '@/shared/ui/StatTile';
import { EmptyState } from '@/shared/ui/ui';
import { Icon, type IconName } from '@/shared/ui/icons';
import { api } from '@/shared/lib/api';
import { canSee } from '@/shared/lib/modules';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { can, canSeeDay, fullAccess } from '@/shared/lib/can';

type Stats = {
  // null: this person can't see every lead (no leads.view_all), so the lead tiles are hidden
  leads_total: number | null; leads_new: number | null; leads_this_week: number | null; leads_last_week: number | null;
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

function AdminDashboard() {
  const me = useMe();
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
  // full access or the person reports to this viewer (canSeeDay). Anyone else's name stays plain text.
  const personHref = (u: User, from: string) => canSee(me, 'monitoring') && canSeeDay(me, u)
    ? withFrom(`/admin/monitoring?tab=person&person=${u.id}`, from) : null;

  const pending = users.filter((u) => u.status === 'pending');
  const others = users.filter((u) => u.status !== 'pending' && u.status !== 'rejected'); // rejected: in Approvals
  const staffTable = (from: string) => <StaffTable rows={others} me={me} roleById={roleById} personHref={personHref} from={from} />;
  if (open === 'staff') return (
    <Panel label="Staff" onClose={close}>
      <h1 className="text-2xl font-bold">Staff</h1>
      {staffTable(`${HERE}?open=staff`)}
    </Panel>
  );
  // Links only to pages this person can open (the sidebar hides the others too)
  const leadsHref = can(me, 'leads.view_all') ? '/admin/leads' : '/employee/dashboard';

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
          <p className="text-sm text-slate-500">{todayLong()}</p>
          <h1 className="mt-1 text-2xl font-bold md:text-3xl">
            {greeting()}, {me.name.split(' ')[0]} <span aria-hidden>👋</span>
          </h1>
          <p className="mt-1 text-sm text-slate-600">{summary}</p>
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
          <Link key={a.label} href={a.href} className={i === 0 ? 'btn-gold' : 'btn-ghost'}>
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
            <StatTile label="All leads" value={stats.leads_total} icon="list" tone="slate" href={leadsHref} hint="Since the start" />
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

      <section id="approvals" className="hidden scroll-mt-6 space-y-3 lg:block">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-bold">Waiting for approval ({pending.length})</h2>
          <Link href={`${HERE}?open=approvals`} className="btn-dark">All approvals</Link>
        </div>
        {pending.length === 0 && <EmptyState tone="done" title="All caught up!" text="No one is waiting for approval. New sign-ups will show here." />}
        {pending.map((u) => <ApproveCard key={u.id} user={u} perms={perms} onDone={load} />)}
      </section>

      <section id="staff" className="hidden scroll-mt-6 space-y-3 lg:block">
        <h2 className="text-lg font-bold">Staff</h2>
        {staffTable(HERE)}
      </section>
    </div>
  );
}

/** A panel over the dashboard (approvals, staff), with a × back to the dashboard on every screen size. */
function Panel({ label, onClose, children }: { label: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <button type="button" onClick={onClose} aria-label={`Close ${label}`}
          className="flex h-9 w-9 items-center justify-center rounded-full text-xl text-slate-600 ring-1 ring-slate-200 hover:bg-stone-100 hover:text-slate-900">
          <span aria-hidden>×</span>
        </button>
      </div>
      {children}
    </div>
  );
}

type RoleInfo = Map<number, { name: string; permissions: string[] }>;

/** Approved staff: name (opens their day when the viewer may see monitoring), email, role, permissions, status. */
function StaffTable({ rows, me, roleById, personHref, from }: {
  rows: User[]; me: ReturnType<typeof useMe>; roleById: RoleInfo;
  personHref: (u: User, from: string) => string | null; from: string;
}) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
          <tr><th className="p-3">Name</th><th className="p-3">Email</th><th className="p-3">Role</th><th className="p-3">Permissions</th><th className="p-3">Status</th><th className="p-3" /></tr>
        </thead>
        <tbody>
          {rows.map((u) => (
            <tr key={u.id} className="border-t">
              <td className="p-3 font-medium">
                {(() => {
                  const href = personHref(u, from);
                  return href ? <Link href={href} className="underline-offset-2 hover:underline">{u.name}</Link> : u.name;
                })()}
              </td>
              <td className="p-3">{u.email}</td>
              <td className="p-3">{(u.role_id != null && roleById.get(u.role_id)?.name) || u.role}</td>
              {/* what the role gives plus their own extras (since roles, `permissions` are only the extras) */}
              <td className="p-3 text-xs text-slate-500">{u.role === 'admin' ? 'all' : [...new Set([...(u.role_id != null ? roleById.get(u.role_id)?.permissions ?? [] : []), ...u.permissions])].join(', ')}</td>
              <td className="p-3">{u.status}</td>
              <td className="p-3 text-right">
                {/* Staff are managed in one place: Manage employees (edit, permissions, disable / enable) */}
                {fullAccess(me) && u.id !== me.id && (
                  <Link href={`/admin/users/${u.id}`} className="text-xs font-semibold underline">Edit</Link>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
