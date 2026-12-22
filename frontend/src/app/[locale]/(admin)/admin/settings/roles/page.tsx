'use client';
// Settings > Roles (Part 3): the roles and their permissions. Only the super admin (roles.manage) changes them; the
// server refuses anyone else. (The `roles` area, modules.ini.) × at the top right goes back to Manage settings, or the start page for someone who can't open it (22 Dec).
import CloseBar from '@/shared/ui/CloseBar';
import { useMe } from '@/shared/lib/me';
import { backTarget, mayOpen } from '@/shells/portal/nav';
import RolesAdmin from '@/features/roles/RolesAdmin';

export default function RolesPage() {
  const me = useMe();
  return (
    <div className="space-y-6">
      <CloseBar title="Roles" sub="A role is a named set of permissions. People get one role; their own extra ticks add to it."
        backLabel="Settings" backTo={backTarget('/admin/settings', me.permissions)} canOpen={(p) => mayOpen(p, me.permissions)} />
      <RolesAdmin />
    </div>
  );
}
