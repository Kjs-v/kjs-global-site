'use client';
import { useState } from 'react';
import Link from 'next/link';
import { type Perm, type StaffUser as User } from '@/features/approvals/ApproveCard';
import { heldAreas } from '@/features/roles/roles';
import type { useMe } from '@/shared/lib/me';
import { Chip } from '@/shared/ui/ui';
import { fullAccess } from '@/shared/lib/can';
import { withFrom } from '@/shared/lib/safe-url';
import PermissionLabels from './PermissionLabels';

type RoleInfo = Map<number, { name: string; permissions: string[] }>;

const STATUS_TONE: Record<string, 'ok' | 'bad' | 'warn' | 'plain'> = { active: 'ok', disabled: 'bad', pending: 'warn' };

/** Approved staff: name (opens their day when the viewer may see monitoring), email, role, permissions, status.
 * Permissions as one label per area ("Leads 1/4"); a click opens what is inside, one at a time in the whole table. */
export default function StaffTable({ rows, me, roleById, perms, personHref, from }: {
  rows: User[]; me: ReturnType<typeof useMe>; roleById: RoleInfo; perms: Perm[];
  personHref: (u: User, from: string) => string | null; from: string;
}) {
  const [open, setOpen] = useState<{ id: number; area: string } | null>(null);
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
              <td className="min-w-[20rem] px-4 py-3 text-xs text-portal-muted">{u.role === 'admin' ? 'Everything' : (
                <PermissionLabels areas={heldAreas(perms, u)} open={open?.id === u.id ? open.area : null}
                  onToggle={(area) => setOpen((o) => (o?.id === u.id && o.area === area ? null : { id: u.id, area }))} />
              )}</td>
              <td className="px-4 py-3"><Chip tone={STATUS_TONE[u.status] ?? 'plain'}><span className="capitalize">{u.status}</span></Chip></td>
              <td className="px-4 py-3 text-right">
                {/* Staff are managed in one place: Manage employees (edit, permissions, disable / enable) */}
                {fullAccess(me) && u.id !== me.id && (
                  <Link href={withFrom(`/admin/users/${u.id}`, from)} className="text-xs font-semibold text-portal-gold-text hover:underline">Edit<span className="sr-only"> {u.name}</span></Link>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
