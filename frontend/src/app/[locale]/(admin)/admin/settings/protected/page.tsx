'use client';
// Settings > Protected permissions (plan F): the super admin only (roles.manage); the server refuses anyone else.
// × at the top right goes back to Manage settings (22 Dec; the menu opens it, not Roles).
import CloseBar from '@/shared/ui/CloseBar';
import { useMe } from '@/shared/lib/me';
import { backTarget, mayOpen } from '@/shells/portal/nav';
import ProtectedAdmin from '@/features/roles/ProtectedAdmin';

export default function ProtectedPage() {
  const me = useMe();
  return (
    <div className="space-y-6">
      <CloseBar title="Protected permissions" sub="Give trusted admins a role with “Give protected permissions”, so they can hand these out without you."
        backLabel="Settings" backTo={backTarget('/admin/settings', me.permissions)} canOpen={(p) => mayOpen(p, me.permissions)} />
      <ProtectedAdmin />
    </div>
  );
}
