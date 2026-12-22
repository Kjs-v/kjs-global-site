'use client';
// Leave types and their policies. A type is archived, never deleted. A policy is a version from a date on: a change is a
// new version, so days already given stay as they were.
import { useState } from 'react';
import { api } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { Button, Card, Chip, fmtDay, todayIST } from '@/shared/ui/ui';
import { policyText, type LeaveType, type People, type Policy } from './api';
import PolicyForm from './PolicyForm';
import { useLoad } from './useLoad';

export default function LeaveTypes() {
  const { data, err, load } = useLoad<LeaveType[]>('/leave/types');
  const { data: people } = useLoad<People>('/leave/people');
  const [adding, setAdding] = useState(false);
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!data) return <Loading />;
  const done = () => { setAdding(false); load(); };
  return (
    <div className="space-y-4">
      {data.map((t) => <TypeCard key={t.id} t={t} departments={people?.departments ?? []} onSaved={load} />)}
      {adding
        ? <Card title="New leave type"><TypeForm departments={people?.departments ?? []} onSaved={done} onCancel={() => setAdding(false)} /></Card>
        : <Button onClick={() => setAdding(true)}>Add a leave type</Button>}
    </div>
  );
}

function rules(t: LeaveType): string {
  return [
    t.departments.length ? `only ${t.departments.join(', ')}` : 'everyone',
    t.min_service_months ? `after ${t.min_service_months} months of service` : '',
    t.half_day ? 'half days allowed' : 'whole days only', t.needs_document ? 'needs a document' : '',
  ].filter(Boolean).join(', ');
}

function TypeCard({ t, departments, onSaved }: { t: LeaveType; departments: string[]; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [open, setOpen] = useState(false);
  return (
    <Card title={t.name} sub={rules(t)} action={(
      <span className="flex flex-wrap items-center gap-2">
        {t.archived && <Chip>Archived</Chip>}
        {!t.paid && <Chip>Unpaid</Chip>}
        {t.paid && <Button size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide policies' : 'Policies'}</Button>}
        <Button size="sm" onClick={() => setEditing(!editing)}>{editing ? 'Close' : 'Edit'}</Button>
      </span>
    )}>
      {editing && <TypeForm t={t} departments={departments} onSaved={() => { setEditing(false); onSaved(); }} onCancel={() => setEditing(false)} />}
      {open && <Policies t={t} />}
    </Card>
  );
}

function TypeForm({ t, departments, onSaved, onCancel }: { t?: LeaveType; departments: string[]; onSaved: () => void; onCancel: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body = {
      name: String(f.get('name')).trim(), half_day: f.get('half_day') === 'on', needs_document: f.get('needs_document') === 'on',
      departments: f.getAll('departments'), min_service_months: Number(f.get('min_service_months')),
      ...(t ? { archived: f.get('archived') === 'on' } : { code: String(f.get('code')).trim(), paid: f.get('paid') === 'on' }),
    };
    setBusy(true);
    setErr('');
    try {
      await api(t ? `/leave/types/${t.id}` : '/leave/types', { method: t ? 'PATCH' : 'POST', body });
      toast('Saved');
      onSaved();
    } catch (x) {
      setErr(errorText(x, 'Could not save.'));
      setBusy(false);
    }
  }
  return (
    <form onSubmit={send} className="space-y-3 text-sm">
      <div className="flex flex-wrap items-end gap-3">
        <label><span className="label">Name</span><input name="name" required minLength={2} maxLength={60} defaultValue={t?.name} className="input" /></label>
        {!t && <label><span className="label">Short code (never changes)</span><input name="code" required pattern="[a-z][a-z0-9_]{1,29}" title="Small letters, digits and _" className="input" /></label>}
        <label><span className="label">Months of service first</span><input name="min_service_months" type="number" min="0" max="600" required defaultValue={t?.min_service_months ?? 0} className="input w-28" /></label>
      </div>
      <div className="flex flex-wrap gap-4">
        {!t && <Tick name="paid" label="Paid: has a balance" on />}
        <Tick name="half_day" label="Half days allowed" on={t?.half_day ?? true} />
        <Tick name="needs_document" label="Needs a document" on={t?.needs_document ?? false} />
        {t && <Tick name="archived" label="Archived: nobody can ask for it" on={t.archived} />}
      </div>
      <fieldset><legend className="label">Only for these departments (none ticked = everyone)</legend>
        <div className="flex flex-wrap gap-3">
          {[...new Set([...departments, ...(t?.departments ?? [])])].map((d) => (
            <label key={d} className="flex items-center gap-1.5"><input type="checkbox" name="departments" value={d} defaultChecked={t?.departments.includes(d)} /> {d}</label>
          ))}
        </div>
      </fieldset>
      {err && <p role="alert" className="text-red-700">{err}</p>}
      <div className="flex gap-2"><Button type="submit" variant="primary" disabled={busy}>Save</Button><Button onClick={onCancel}>Cancel</Button></div>
    </form>
  );
}

export function Tick({ name, label, on }: { name: string; label: string; on: boolean }) {
  return <label className="flex items-center gap-1.5"><input type="checkbox" name={name} defaultChecked={on} /> {label}</label>;
}

function Policies({ t }: { t: LeaveType }) {
  const toast = useToast();
  const { data, err, load } = useLoad<Policy[]>(`/leave/types/${t.id}/policies`);
  const [adding, setAdding] = useState(false);
  const [failed, setFailed] = useState('');
  async function remove(p: Policy) {
    setFailed('');
    try {
      await api(`/leave/policies/${p.id}`, { method: 'DELETE' });
      toast('Policy removed');
      load();
    } catch (x) {
      setFailed(errorText(x, 'Could not remove it.'));
    }
  }
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!data) return <Loading />;
  const current = data.find((p) => p.effective_from <= todayIST())?.id; // newest first
  return (
    <div className="mt-3 space-y-3 text-sm">
      {!data.length && <p className="text-amber-700">No policy yet: nobody gets {t.name} until there is one.</p>}
      {data.map((p) => (
        <div key={p.id} className="flex flex-wrap items-start justify-between gap-2 border-t pt-3">
          <div className="max-w-2xl"><p className="font-semibold">From {fmtDay(p.effective_from, true)} {p.id === current && <Chip tone="ok">Now</Chip>}</p><p className="text-slate-600">{policyText(p)}</p></div>
          <Button size="sm" variant="danger" onClick={() => void remove(p)}>Remove</Button>
        </div>
      ))}
      {failed && <p role="alert" className="text-red-700">{failed}</p>}
      {adding ? <PolicyForm typeId={t.id} last={data[0]} onSaved={() => { setAdding(false); load(); }} onCancel={() => setAdding(false)} /> : <Button size="sm" onClick={() => setAdding(true)}>New policy</Button>}
    </div>
  );
}
