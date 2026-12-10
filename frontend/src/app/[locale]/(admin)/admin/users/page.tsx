'use client';
// Manage employees: every staff account, the one place to manage staff. Tabs by status (Accepted, Rejected,
// Pending, Disabled, All) with counts. Row actions: Edit (the User form), Permissions (the same page, at its
// Permissions box), Disable / Enable. "+ Create user" opens the User Creation Form.
// Who may do what (the server checks it too): editing and permissions are an admin's; anyone who manages
// staff may disable, only an admin turns an account back on. Nobody acts on their own account here.
// A name opens that person's day in Employee Monitoring where the viewer may see it (mayOpenDay, the dashboard's
// rule), with no × (no ?from=): Back returns here. The tab and the search are kept in the address
// (?tab=disabled&q=dev), so Back, a reload and a shared link show the same list.
import PageTabs from '@/shells/portal/PageTabs';
import { EMPLOYEE_TABS } from '@/shells/portal/nav';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import Loading from '@/shared/ui/Loading';
import DataTable, { type RowAction } from '@/shared/ui/DataTable';
import { useMe } from '@/shared/lib/me';
import { useToast } from '@/shared/ui/Toast';
import { buttonClass, Chip, PageTitle, Segmented } from '@/shared/ui/ui';
import { api, ApiFailure } from '@/shared/lib/api';
import { type StaffUser } from '@/features/users/api';
import LoadError from '@/shared/ui/LoadError';
import { fullAccess, mayOpenDay } from '@/shared/lib/can';
import { canSee } from '@/shared/lib/modules';
import { withFrom } from '@/shared/lib/safe-url';
import { paramFrom, withParams } from '@/shared/lib/address';
import { personLink } from '@/features/monitoring/person';

type Tab = 'active' | 'rejected' | 'pending' | 'disabled' | 'all';
const TABS: [Tab, string][] = [['active', 'Accepted'], ['rejected', 'Rejected'], ['pending', 'Pending'], ['disabled', 'Disabled'], ['all', 'All']];
const TAB_KEYS = TABS.map(([t]) => t);
// Read once when the page starts: it is only drawn in the browser (PortalShell waits for the account)
const fromAddress = (key: string, allowed?: readonly string[]) =>
  typeof window === 'undefined' ? '' : paramFrom(window.location.search, key, allowed);

// useSearchParams needs a Suspense boundary
export default function UsersPage() {
  return <Suspense fallback={<Loading />}><Users /></Suspense>;
}

function Users() {
  const me = useMe();
  const toast = useToast();
  const [rows, setRows] = useState<StaffUser[] | null>(null);
  // Role names for the Access column (Settings > Roles); none yet or not loaded: Admin / Employee as before
  const [roleNames, setRoleNames] = useState<Map<number, string>>(new Map());
  const rolesOn = canSee(me, 'roles');
  useEffect(() => {
    if (!rolesOn) return; // the roles area is off: no request (it would answer module_off)
    api<{ id: number; name: string }[]>('/admin/roles').then((r) => setRoleNames(new Map(r.map((x) => [x.id, x.name])))).catch(() => {});
  }, [rolesOn]);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [tab, setTab] = useState<Tab>(() => (fromAddress('tab', TAB_KEYS) || 'active') as Tab);
  const query = useState(() => fromAddress('q'));
  const [q, setQ] = query;
  // The address follows the tab and the search (Accepted, the usual one, and an empty search are left out).
  // replaceState(null, ...): Next copies its own history state and updates its router (useSearchParams), so a
  // later router update can't write the old address back. Passing window.history.state would skip that.
  const written = useRef(new Set<string>()); // the queries we wrote, not yet seen back from the router
  useEffect(() => {
    const next = withParams(window.location.href, { tab: tab === 'active' ? '' : tab, q });
    if (next === window.location.href) return;
    written.current.add(new URL(next).searchParams.toString());
    window.history.replaceState(null, '', next);
  }, [tab, q]);
  // A link changed the address while the page stays open (the "Manage employees" tab from ?tab=disabled):
  // show what the address says. Our own writes coming back (even late, while typing) are skipped.
  const params = useSearchParams();
  useEffect(() => {
    const now = params.toString();
    if (written.current.has(now)) {
      if (now === new URLSearchParams(window.location.search).toString()) written.current.clear(); // caught up
      return;
    }
    setTab((paramFrom(now, 'tab', TAB_KEYS) || 'active') as Tab);
    setQ(paramFrom(now, 'q'));
  }, [params, setQ]);
  const load = useCallback(() => {
    setLoadErr(null);
    api<StaffUser[]>('/admin/users')
      .then(setRows)
      .catch((e) => { setRows([]); setLoadErr(e); });
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  const names = new Map((rows ?? []).map((u) => [u.id, u.name]));
  const count = (t: Tab) => (rows ?? []).filter((u) => t === 'all' || u.status === t).length;
  const shown = rows === null ? null : rows.filter((u) => tab === 'all' || u.status === tab);
  const admin = fullAccess(me); // the server's own rule: existing accounts are an admin's to change

  async function setStatus(u: StaffUser, status: 'active' | 'disabled') {
    const verb = status === 'disabled' ? 'Disable' : 'Enable';
    if (!confirm(`${verb} ${u.name}?${status === 'disabled' ? ' They are logged out at once and can no longer log in.' : ''}`)) return;
    try {
      await api(`/admin/users/${u.id}/status`, { method: 'POST', body: { status } });
      toast(`${u.name} is ${status === 'disabled' ? 'disabled' : 'enabled again'}`);
      load();
    } catch (e) {
      toast(e instanceof ApiFailure ? e.message : 'Could not change it. Please try again.', 'error');
    }
  }

  function actions(u: StaffUser): RowAction[] {
    if (u.id === me.id) return [];
    if (u.status === 'pending' || u.status === 'rejected') {
      // A sign-up is decided in Approvals (approve sets the permissions, reject needs a reason)
      return [{ label: u.status === 'pending' ? 'Approve or reject' : 'See in Approvals', href: withFrom('/admin/approvals', '/admin/users') }];
    }
    const out: RowAction[] = [];
    if (admin) out.push({ label: 'Edit', href: `/admin/users/${u.id}` });
    if (admin && u.role !== 'admin') out.push({ label: 'Permissions', href: `/admin/users/${u.id}#permissions` });
    if (u.status === 'active' && (admin || u.role !== 'admin')) out.push({ label: 'Disable', onClick: () => setStatus(u, 'disabled') });
    if (u.status === 'disabled' && admin) out.push({ label: 'Enable', onClick: () => setStatus(u, 'active') });
    return out;
  }

  return (
    <div className="space-y-5">
      <PageTabs tabs={EMPLOYEE_TABS} label="Employees" />
      <PageTitle title="Manage employees" sub="Staff accounts. New sign-ups are approved or rejected in All approvals.">
        {admin && <Link href="/admin/users/new" className={buttonClass('primary')}>+ Create user</Link>}
      </PageTitle>
      <Segmented label="Show" value={tab} onChange={setTab} options={TABS.map(([key, label]) => ({ key, label: `${label} (${count(key)})` }))} />
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      <DataTable
        rows={shown}
        rowKey={(u) => u.id}
        noun="Users"
        search={(u) => `${u.name} ${u.email} ${u.phone ?? ''} ${u.employee_code} ${u.branch} ${u.job_title ?? ''}`}
        query={query}
        empty={{ title: tab === 'all' ? 'No users yet' : `No ${TABS.find(([t]) => t === tab)![1].toLowerCase()} employees` }}
        columns={[
          // Their day where the viewer may see it; else (an admin) the Edit page as before; else plain text.
          // Edit stays in the row's actions too.
          { label: 'Name', cell: (u) => {
            const href = mayOpenDay(me, u) ? personLink(u.id) : admin && u.id !== me.id ? `/admin/users/${u.id}` : null;
            return href
              ? <Link href={href} className="font-semibold text-portal-ink underline-offset-2 hover:text-portal-gold-text hover:underline">{u.name}</Link>
              : <span className="font-semibold text-portal-ink">{u.name}</span>;
          } },
          { label: 'Email', className: 'max-w-[14rem] truncate', cell: (u) => u.email },
          { label: 'Employee Code', cell: (u) => u.employee_code || '—' },
          { label: 'Department', cell: (u) => u.branch || '—' },
          { label: 'Job title', cell: (u) => u.job_title || '—' },
          { label: 'Access', cell: (u) => (u.role_id != null && roleNames.get(u.role_id)) || (u.role === 'admin' ? 'Admin' : 'Employee') },
          { label: 'Reporting To', cell: (u) => (u.reporting_to ? names.get(u.reporting_to) ?? '—' : '—') },
          { label: 'Status', cell: (u) => (
            <span title={u.status === 'rejected' && u.rejection_reason ? `Reason: ${u.rejection_reason}` : undefined}>
              <Chip tone={u.status === 'active' ? 'ok' : u.status === 'pending' ? 'warn' : u.status === 'disabled' ? 'bad' : 'plain'}>
                <span className="capitalize">{u.status === 'active' ? 'accepted' : u.status}</span>
              </Chip>
            </span>
          ) },
        ]}
        actions={actions}
      />
    </div>
  );
}
