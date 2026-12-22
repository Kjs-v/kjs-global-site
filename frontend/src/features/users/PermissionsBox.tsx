'use client';
// What an approved employee may do, changed after approval (Manage employees > edit). Admin only (the server
// checks it too). Saved with its own button; it applies on the person's next click, no log out needed.
// "See and work on leads" (leads.view) is always on. /admin/users/<id>#permissions opens the page at this box.
// What their role gives shows ticked and greyed ("from their role"): only the extras are saved, never those.
import { useEffect, useRef, useState } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { type StaffUser } from './api';
import type { Perm } from '@/features/approvals/ApproveCard';
import { useToast } from '@/shared/ui/Toast';
import Spinner from '@/shared/ui/Spinner';

export default function PermissionsBox({ user, onSaved }: { user: StaffUser; onSaved: (u: StaffUser) => void }) {
  const [perms, setPerms] = useState<Perm[] | null>(null);
  const [chosen, setChosen] = useState<string[]>(user.permissions);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const box = useRef<HTMLElement>(null);
  const toast = useToast();

  useEffect(() => {
    api<Perm[]>('/admin/permissions').then(setPerms).catch(() => setErr('Could not load the permissions list.'));
  }, []);
  // Opened from "Permissions" in the list: bring the box into view once it is drawn
  useEffect(() => {
    if (perms && window.location.hash === '#permissions') box.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [perms]);

  // Their role's permissions (none without a role): access = these + the extras (permissions.effective_permissions)
  const fromRole = new Set(user.role_id != null ? user.role_permissions ?? [] : []);
  const changed = [...chosen].sort().join() !== [...user.permissions].sort().join();

  async function save() {
    setBusy(true);
    setErr('');
    try {
      const u = await api<StaffUser>(`/admin/users/${user.id}/permissions`, { method: 'PUT', body: { permissions: chosen } });
      setChosen(u.permissions);
      onSaved(u);
      toast(`Saved. ${user.name.split(' ')[0]}'s new permissions apply on their next click`);
    } catch (e) {
      setErr(errorText(e, 'Could not save. Please try again.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="permissions" ref={box} className="card max-w-3xl scroll-mt-16 space-y-3 p-6">
      <div>
        <h2 className="text-xl font-semibold">Permissions</h2>
        <p className="text-sm text-slate-500">What {user.name.split(' ')[0]} may do in the portal. Changes apply on their next click.</p>
        {fromRole.size > 0 && <p className="text-sm text-slate-500">Greyed ticks come from their role: to remove one, change the role (Settings &gt; Roles).</p>}
      </div>
      {perms === null && !err && <p className="text-sm text-slate-400">Loading…</p>}
      {perms && (
        <div className="grid gap-1 sm:grid-cols-2">
          {perms.map((p) => {
            // Greyed only when the role alone gives it: an extra the role also gives stays removable (else it
            // would sit hidden and outlive the role dropping it)
            const extra = chosen.includes(p.key);
            const role = fromRole.has(p.key) && !extra;
            return (
              <label key={p.key} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={role || chosen.includes(p.key)}
                  disabled={role || p.key === 'leads.view' || busy || p.can_give === false}
                  title={role ? 'From their role' : p.can_give === false ? 'Only the super admin or a trusted admin can change this one' : undefined}
                  onChange={(e) => setChosen((c) => (e.target.checked ? [...c, p.key] : c.filter((k) => k !== p.key)))}
                />
                {p.label}
                {role && <span className="text-xs text-slate-400">from their role</span>}
                {extra && fromRole.has(p.key) && <span className="text-xs text-slate-400">also from their role</span>}
                {!role && p.can_give === false && <span aria-hidden className="text-xs text-slate-400">🔒</span>}
              </label>
            );
          })}
        </div>
      )}
      {err && <p className="text-sm text-red-700">{err}</p>}
      <div className="flex gap-2">
        <button disabled={busy || !changed || !perms} onClick={save} className="btn-dark disabled:opacity-50">{busy && <Spinner />}{busy ? 'Saving…' : 'Save permissions'}</button>
        {changed && <button disabled={busy} onClick={() => setChosen(user.permissions)} className="btn-ghost">Undo changes</button>}
      </div>
    </section>
  );
}
