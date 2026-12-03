'use client';
// Settings > Roles (Part 3): the roles and their permissions. Only the super admin (roles.manage) changes them; the
// server refuses anyone else. (The `roles` area, modules.ini.)
import Link from 'next/link';
import { PageTitle } from '@/shared/ui/ui';
import RolesAdmin from '@/features/roles/RolesAdmin';

export default function RolesPage() {
  return (
    <div className="space-y-6">
      <PageTitle title="Roles" sub="A role is a named set of permissions. People get one role; their own extra ticks add to it.">
        <Link href="/admin/settings" className="btn-ghost">Config files</Link>
      </PageTitle>
      <RolesAdmin />
    </div>
  );
}
