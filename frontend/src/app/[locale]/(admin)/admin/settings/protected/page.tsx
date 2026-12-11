'use client';
// Settings > Protected permissions (plan F): the super admin only (roles.manage); the server refuses anyone else.
import Link from 'next/link';
import { PageTitle } from '@/shared/ui/ui';
import ProtectedAdmin from '@/features/roles/ProtectedAdmin';

export default function ProtectedPage() {
  return (
    <div className="space-y-6">
      <PageTitle title="Protected permissions" sub="Give trusted admins a role with “Give protected permissions”, so they can hand these out without you.">
        <Link href="/admin/settings/roles" className="btn-ghost">Roles</Link>
      </PageTitle>
      <ProtectedAdmin />
    </div>
  );
}
