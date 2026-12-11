'use client';
// Manage employees: every staff account, the one place to manage staff. Tabs by status (Accepted, Rejected,
// Pending, Disabled, All) with counts. Row actions: Edit (the User form), Permissions (the same page, at its
// Permissions box), Disable / Enable. "+ Create user" opens the User Creation Form.
// Who may do what (the server checks it too): editing and permissions are an admin's; anyone who manages
// staff may disable, only an admin turns an account back on. Nobody acts on their own account here.
// A name opens that person's day in Employee Monitoring where the viewer may see it (mayOpenDay, the dashboard's
// rule), with no × (no ?from=): Back returns here. The tab is kept in the address (?tab=disabled), so Back and a
// reload show the same tab; the search comes back after Back from a name.
import PageTabs from '@/shells/portal/PageTabs';
import { EMPLOYEE_TABS } from '@/shells/portal/nav';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Suspense, useCallback, useEffect, useState } from 'react';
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
import { isLinkToPage, paramFrom, withParams } from '@/shared/lib/address';
import { personLink } from '@/features/monitoring/person';

type Tab = 'active' | 'rejected' | 'pending' | 'disabled' | 'all';
const TABS: [Tab, string][] = [['active', 'Accepted'], ['rejected', 'Rejected'], ['pending', 'Pending'], ['disabled', 'Disabled'], ['all', 'All']];
const TAB_KEYS = TABS.map(([t]) => t);
// The search box's text, saved when a name is clicked and given back once when this page opens again (Back from
// that day), to the same person only. Coming back later through the menu (or after a log-in as someone else)
// starts with an empty search. sessionStorage: this browser tab only; blocked storage: simply not kept.
const SEARCH_KEY = 'kjs.users.search';
function takeSearch(userId: number): string {
  try {
    if (typeof window === 'undefined') return '';
    const raw = window.sessionStorage.getItem(SEARCH_KEY); // removed once the page is open (dropSearch)
    const saved = raw ? (JSON.parse(raw) as { user?: unknown; q?: unknown }) : null;
    return saved?.user === userId && typeof saved.q === 'string' ? saved.q : '';
  } catch { return ''; }
}
function dropSearch() {
  try { window.sessionStorage.removeItem(SEARCH_KEY); } catch { /* nothing kept */ }
}
function saveSearch(userId: number, q: string) {
  try {
    if (q) window.sessionStorage.setItem(SEARCH_KEY, JSON.stringify({ user: userId, q }));
  } catch { /* private mode or storage full: the search just isn't kept */ }
}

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
  // The tab IS the address (?tab=disabled; Accepted, the usual one, is left out): a click only changes the address,
  // so Back, a link ("Manage employees" from ?tab=disabled) and a reload always show what the address says.
  // replaceState(null, ...): Next copies its own history state and updates its router (useSearchParams), so a
  // later router update can't write the old address back. (Passing window.history.state would skip that.)
  const params = useSearchParams();
  const tab = (paramFrom(params.toString(), 'tab', TAB_KEYS) || 'active') as Tab;
  const setTab = (t: Tab) => {
    const next = withParams(window.location.href, { tab: t === 'active' ? '' : t });
    if (next !== window.location.href) window.history.replaceState(null, '', next);
  };
  // The search is not in the address: typing then never goes through the router, so it can't race a tab click
  // (review of #39). It comes back after Back from a name (takeSearch / saveSearch above).
  const query = useState(() => takeSearch(me.id));
  const q = query[0];
  useEffect(dropSearch, []); // given back once only (here, not in takeSearch: React may run that twice)
  // A link to this same page (the sidebar's "Employees", the "People" tab) while it is open: Next.js keeps the page
  // and only changes the address, so the tab follows but the search would stay. Such a click starts a fresh list.
  // (The search is not kept in the address on purpose: typing would go through the router and could undo a tab
  // click, review of #39. Not covered: Ctrl K quick find opening this same page keeps the search; rare.)
  const setQ = query[1];
  const [fresh, setFresh] = useState(0); // a new value starts the table again (page 1, its own row count)
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (!isLinkToPage(e, '/admin/users', window.location.origin)) return;
      setQ('');
      setFresh((n) => n + 1);
    };
    document.addEventListener('click', onClick, true); // capture: before Next.js handles the link
    return () => document.removeEventListener('click', onClick, true);
  }, [setQ]);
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
        key={fresh}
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
            const day = mayOpenDay(me, u);
            const href = day ? personLink(u.id) : admin && u.id !== me.id ? `/admin/users/${u.id}` : null;
            return href
              ? <Link href={href} onClick={() => { if (day) saveSearch(me.id, q); /* only Back from a day gives it back */ }} className="font-semibold text-portal-ink underline-offset-2 hover:text-portal-gold-text hover:underline">{u.name}</Link>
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
