'use client';
// Users > edit one person (same form as creating; the email can't change), and below it what they may do
// (their role: the role picker; their own extra permissions: admin only, for an approved employee who isn't you).
// × at the top right goes back to Users, asking "Leave anyway?" first while the form is half filled (22 Dec).
import { useParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import PermissionsBox from '@/features/users/PermissionsBox';
import RolePicker from '@/features/roles/RolePicker';
import { can, fullAccess } from '@/shared/lib/can';
import { useMe } from '@/shared/lib/me';
import UserForm from '@/features/users/UserForm';
import { EmptyState } from '@/shared/ui/ui';
import CloseBar from '@/shared/ui/CloseBar';
import { mayOpen } from '@/shells/portal/nav';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { api } from '@/shared/lib/api';
import { type StaffUser } from '@/features/users/api';

export default function EditUserPage() {
  const { id } = useParams<{ id: string }>();
  const [user, setUser] = useState<StaffUser | null | undefined>(undefined);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const me = useMe();
  const load = useCallback(() => {
    setLoadErr(null);
    // No single-user route: the list is small, so pick the person from it
    api<StaffUser[]>('/admin/users').then((all) => setUser(all.find((u) => String(u.id) === id) ?? null)).catch(setLoadErr);
  }, [id]);
  useEffect(() => {
    load();
  }, [load]);
  return (
    <div className="space-y-5">
      <CloseBar title={user?.name ?? 'Edit user'} backLabel="Users" backTo="/admin/users" canOpen={(p) => mayOpen(p, me.permissions)} />
      {loadErr ? <LoadError error={loadErr} onRetry={load} /> : user === undefined ? <Loading /> : user === null ? <EmptyState title="User not found" /> : (
        <>
          {/* key: another user's page always gets a fresh form, never the last user's fields */}
          <UserForm key={user.id} user={user} onSaved={setUser} />
          {/* Their role (Settings > Roles): the server decides which roles you may give and to whom */}
          {/* Changing an existing account's role is an admin's job on the server; others only a sign-up's */}
          {can(me, 'staff.approve') && user.id !== me.id && (fullAccess(me) || user.status === 'pending') && <RolePicker user={user} onSaved={setUser} />}
          {fullAccess(me) && user.id !== me.id && user.role !== 'admin' && (user.status === 'active' || user.status === 'disabled') && (
            // key: a role change clears their extras on the server; the box starts again (its own save resets it)
            <PermissionsBox key={user.role_id ?? 'none'} user={user} onSaved={setUser} />
          )}
        </>
      )}
    </div>
  );
}
