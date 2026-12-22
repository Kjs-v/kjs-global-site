'use client';
// Settings > Protected permissions (plan F): the super admin only (roles.manage); the server refuses anyone else.
// × at the top right goes back to Roles (22 Dec).
import CloseBar from '@/shared/ui/CloseBar';
import ProtectedAdmin from '@/features/roles/ProtectedAdmin';

export default function ProtectedPage() {
  return (
    <div className="space-y-6">
      <CloseBar title="Protected permissions" sub="Give trusted admins a role with “Give protected permissions”, so they can hand these out without you."
        backLabel="Roles" backTo="/admin/settings/roles" />
      <ProtectedAdmin />
    </div>
  );
}
