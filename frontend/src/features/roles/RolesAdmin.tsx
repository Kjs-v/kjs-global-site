'use client';
// Settings > Roles (the super admin, roles.manage): the roles on the left; on the right the chosen role's name and its
// permissions as ticks grouped by area, Save, "New people get this role", and Delete (a role people have asks where
// they move). The server checks every rule again (roles.manage only in Super admin, the limit, names, a role saved by
// someone else meanwhile); its message is shown as it is.
import { useCallback, useEffect, useState } from 'react';
import { api, ApiFailure } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { Msg, Pill } from '@/shared/ui/ui';
import { useToast } from '@/shared/ui/Toast';
import type { Role } from './api';
import { groupPermissions, samePermissions, toggle, type PermissionRow } from './roles';

type Note = { ok: boolean; text: string } | null;
const fail = (e: unknown, fallback: string) => (e instanceof ApiFailure ? e.message : fallback);

export default function RolesAdmin() {
  const [roles, setRoles] = useState<Role[] | null>(null);
  const [perms, setPerms] = useState<PermissionRow[]>([]);
  const [err, setErr] = useState<unknown>(null);
  const [picked, setPicked] = useState<number | 'new' | null>(null);
  const toast = useToast();
  const load = useCallback(() => {
    setErr(null);
    return Promise.all([api<Role[]>('/admin/roles'), api<PermissionRow[]>('/admin/permissions')])
      .then(([r, p]) => { setRoles(r); setPerms(p); setPicked((x) => x ?? r[0]?.id ?? null); })
      .catch(setErr);
  }, []);
  useEffect(() => { load(); }, [load]);
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!roles) return <Loading />;
  const role = picked === 'new' ? null : roles.find((r) => r.id === picked) ?? null;
  return (
    <div className="grid gap-4 md:grid-cols-[16rem_1fr]">
      <aside className="card divide-y self-start">
        {roles.map((r) => (
          <button key={r.id} type="button" onClick={() => setPicked(r.id)} aria-pressed={picked === r.id}
            className={`flex w-full items-center justify-between gap-2 p-3 text-left text-sm ${picked === r.id ? 'bg-slate-100 font-semibold' : 'hover:bg-slate-50'}`}>
            <span>{r.name}</span>
            <span className="flex items-center gap-1 text-xs text-slate-500">
              {r.is_locked && <Pill value="ok" label="locked" />}
              {r.is_default && <Pill value="info" label="default" />}
              {r.people}
            </span>
          </button>
        ))}
        <button type="button" onClick={() => setPicked('new')} className="w-full p-3 text-left text-sm font-semibold text-gold-dark hover:bg-slate-50">+ New role</button>
      </aside>
      {/* key: another role always gets a fresh form (never the last one's ticks) */}
      <RoleEditor key={picked ?? 'none'} role={role} isNew={picked === 'new'} perms={perms} roles={roles}
        onSaved={(id) => { load().then(() => setPicked(id)); }} onDeleted={() => { setPicked(null); load(); }} onRefused={load}
        onAdded={(name) => toast(`Role "${name}" added.`)} />
    </div>
  );
}

function RoleEditor({ role, isNew, perms, roles, onSaved, onDeleted, onRefused, onAdded }: {
  role: Role | null; isNew: boolean; perms: PermissionRow[]; roles: Role[];
  onSaved: (id: number) => void; onDeleted: () => void;
  /** after a refusal: reload the roles (a newer version, a changed people count), keeping what was typed */
  onRefused: () => void;
  onAdded: (name: string) => void;
}) {
  const [name, setName] = useState(role?.name ?? '');
  const [ticks, setTicks] = useState<string[]>(role?.permissions ?? []);
  const [moveTo, setMoveTo] = useState<number | ''>('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Note>(null);
  if (!role && !isNew) return <p className="card p-6 text-sm text-slate-500">Pick a role, or add a new one.</p>;
  const locked = !!role?.is_locked;
  // The name as the server stores it (spaces squeezed), so a saved name never looks changed
  const tidy = name.split(/\s+/).filter(Boolean).join(' ');
  const changed = isNew || tidy !== role!.name || !samePermissions(ticks, role!.permissions);
  // roles.manage belongs to the locked Super admin role only (the server refuses it elsewhere): not offered here
  const offered = perms.filter((p) => p.key !== 'roles.manage');

  async function save() {
    setBusy(true);
    setMsg(null);
    try {
      if (isNew) {
        const r = await api<Role>('/admin/roles', { method: 'POST', body: { name: tidy, permissions: ticks } });
        onAdded(r.name);
        onSaved(r.id);
      } else {
        const body: Record<string, unknown> = { version: role!.version };
        if (tidy !== role!.name) body.name = tidy;
        if (!samePermissions(ticks, role!.permissions)) body.permissions = ticks;
        const r = await api<Role>(`/admin/roles/${role!.id}`, { method: 'PATCH', body });
        setMsg({ ok: true, text: `Saved. ${r.people} ${r.people === 1 ? 'person has' : 'people have'} the new access now.` });
        onSaved(r.id);
      }
    } catch (e) {
      setMsg({ ok: false, text: fail(e, 'Could not save. Please try again.') });
      onRefused();
    } finally {
      setBusy(false);
    }
  }
  async function makeDefault() {
    setBusy(true);
    try { await api(`/admin/roles/${role!.id}`, { method: 'PATCH', body: { version: role!.version, is_default: true } }); onSaved(role!.id); }
    catch (e) { setMsg({ ok: false, text: fail(e, 'Could not change it. Please try again.') }); onRefused(); }
    finally { setBusy(false); }
  }
  async function remove() {
    if (!confirm(`Delete the role "${role!.name}"?`)) return;
    setBusy(true);
    try {
      await api(`/admin/roles/${role!.id}${moveTo ? `?move_to=${moveTo}` : ''}`, { method: 'DELETE' });
      onDeleted();
    } catch (e) {
      setMsg({ ok: false, text: fail(e, 'Could not delete it. Please try again.') });
      onRefused(); // e.g. people got the role meanwhile: the move-to box appears
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card space-y-4 p-5" aria-label={isNew ? 'New role' : `Role ${role!.name}`}>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[14rem] flex-1">
          <label className="label" htmlFor="role-name">Role name</label>
          <input id="role-name" value={name} onChange={(e) => setName(e.target.value)} disabled={locked || busy} className="input" placeholder="Packing supervisor" />
        </div>
        {role && !role.is_default && !locked && <button type="button" onClick={makeDefault} disabled={busy} className="btn-ghost">New people get this role</button>}
      </div>
      {locked && <p className="text-sm text-slate-600">The Super admin role has every permission, always (new ones too). It can&apos;t be changed or deleted.</p>}
      {!locked && groupPermissions(offered).map((g) => (
        <fieldset key={g.area} className="space-y-1">
          <legend className="text-sm font-semibold">{g.area}</legend>
          {g.rows.map((p) => (
            <label key={p.key} className="flex items-start gap-2 text-sm">
              <input type="checkbox" checked={ticks.includes(p.key)} disabled={busy} onChange={() => setTicks(toggle(ticks, p.key))} className="mt-0.5" />
              <span>{p.label} <span className="font-mono text-xs text-slate-400">{p.key}</span></span>
            </label>
          ))}
        </fieldset>
      ))}
      <Msg msg={msg} />
      {!locked && (
        <div className="flex flex-wrap items-center gap-3 border-t pt-4">
          <button type="button" onClick={save} disabled={!changed || busy || name.trim().length < 2} className="btn-dark">{busy ? 'Saving…' : isNew ? 'Add role' : 'Save'}</button>
          {role && !role.is_default && (
            <span className="ml-auto flex flex-wrap items-center gap-2 text-sm">
              {role.people > 0 && (
                <select value={moveTo} onChange={(e) => setMoveTo(e.target.value ? Number(e.target.value) : '')} className="input w-auto" aria-label="Move its people to">
                  <option value="">Move its {role.people} {role.people === 1 ? 'person' : 'people'} to…</option>
                  {roles.filter((r) => r.id !== role.id && !r.is_locked).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                </select>
              )}
              <button type="button" onClick={remove} disabled={busy || (role.people > 0 && !moveTo)} className="text-red-700 underline disabled:opacity-50">Delete role</button>
            </span>
          )}
        </div>
      )}
    </section>
  );
}
