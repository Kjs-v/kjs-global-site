'use client';
// A person's role (Manage employees > a person): pick a role and save. The server decides who may give which role
// (only people below you; only roles within your access, equal ones with "May give a role equal to their own";
// existing accounts are an admin's; never yourself; never the last super admin) and its message is shown.
import { useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { Msg } from '@/shared/ui/ui';
import type { Role } from './api';
import { useMe } from '@/shared/lib/me';
import { givableRoles } from './roles';
import { canSee } from '@/shared/lib/modules';

type Person = { id: number; role_id?: number | null };

export default function RolePicker<T extends Person>({ user, onSaved }: { user: T; onSaved: (u: T) => void }) {
  const [roles, setRoles] = useState<Role[] | null>(null);
  const [pick, setPick] = useState<number | ''>(user.role_id ?? '');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const me = useMe();
  const on = canSee(me, 'roles');
  useEffect(() => {
    if (!on) return; // the roles area is off (modules.ini): no picker, no request
    api<Role[]>('/admin/roles').then(setRoles).catch(() => setRoles([]));
  }, [on]);
  useEffect(() => setPick(user.role_id ?? ''), [user.role_id]);
  if (!on || roles === null || roles.length === 0) return null; // area off, still loading, or no roles yet (before 0044)
  const current = roles.find((r) => r.id === user.role_id);
  const offered = givableRoles(roles, me);

  async function save() {
    if (!pick) return;
    setBusy(true);
    setMsg(null);
    try {
      const u = await api<T>(`/admin/roles/people/${user.id}`, { method: 'PUT', body: { role_id: pick } });
      setMsg({ ok: true, text: 'Role changed. It applies at once; their own extra ticks were cleared.' });
      onSaved(u);
    } catch (e) {
      setMsg({ ok: false, text: errorText(e, 'Could not change the role. Please try again.') });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card space-y-3 p-5" aria-labelledby="role-picker">
      <h2 id="role-picker" className="font-semibold">Role</h2>
      <p className="text-sm text-slate-600">Now: <span className="font-semibold">{current?.name ?? 'none yet'}</span>. A role is a set of permissions; extra ticks below add to it.</p>
      {offered.length === 0 ? (
        <p className="text-sm text-slate-500">There&apos;s no role you may give to this person.</p>
      ) : (
      <div className="flex flex-wrap items-center gap-2">
        <select value={pick} onChange={(e) => setPick(e.target.value ? Number(e.target.value) : '')} disabled={busy} className="input w-auto" aria-label="New role">
          <option value="">Choose a role…</option>
          {/* Only roles the server would let you give (their current one shown above either way) */}
          {offered.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <button type="button" onClick={save} disabled={busy || !pick || pick === user.role_id} className="btn-dark">{busy ? 'Saving…' : 'Change role'}</button>
      </div>
      )}
      <Msg msg={msg} />
    </section>
  );
}
