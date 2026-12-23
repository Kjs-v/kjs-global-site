'use client';
// Everyone's leave balance; open a person for their history, and to add or take days by hand (leave.adjust).
import { useMemo, useState } from 'react';
import { api } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import DataTable, { type Column } from '@/shared/ui/DataTable';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { Button, Card, fmtDay, todayIST } from '@/shared/ui/ui';
import { BalanceCards } from '../LeaveBalances';
import LeaveHistory from '../LeaveHistory';
import { formKey, type People, type PersonBalance } from './api';
import { useLoad } from './useLoad';

export default function LeaveBalancesTab() {
  const { data, err, load } = useLoad<People>('/leave/people');
  const [dept, setDept] = useState('');
  const [open, setOpen] = useState<number | null>(null);
  const rows = useMemo(() => data?.people.filter((p) => !dept || p.department === dept) ?? null, [data, dept]);
  const columns = useMemo<Column<PersonBalance>[]>(() => {
    const types = [...new Map((data?.people ?? []).flatMap((p) => p.balances.map((b) => [b.type_id, b.name] as const))).entries()];
    return [
      { label: 'Name', cell: (p) => <button type="button" className="font-semibold underline" onClick={() => setOpen(p.id)}>{p.name}</button> },
      { label: 'Department', cell: (p) => p.department || '—' },
      { label: 'Joined', cell: (p) => (p.joined_on ? fmtDay(p.joined_on, true) : <span className="text-amber-700">Not set</span>) },
      ...types.map(([id, name]) => ({
        label: name,
        cell: (p: PersonBalance) => {
          const b = p.balances.find((x) => x.type_id === id);
          return b ? <span className={b.available < 0 ? 'text-red-700' : ''}>{b.available}{b.pending > 0 && <span className="text-xs text-slate-500"> ({b.pending} waiting)</span>}</span> : '—';
        },
      })),
    ];
  }, [data]);
  const person = data?.people.find((p) => p.id === open);
  if (err) return <LoadError error={err} onRetry={load} />;
  return (
    <div className="space-y-4">
      {person && <Person key={person.id} p={person} onClose={() => setOpen(null)} onSaved={load} />}
      <label className="block max-w-xs"><span className="label">Department</span>
        <select className="input" value={dept} onChange={(e) => setDept(e.target.value)}>
          <option value="">Everyone</option>
          {data?.departments.map((d) => <option key={d}>{d}</option>)}
        </select>
      </label>
      <DataTable rows={rows} columns={columns} rowKey={(p) => p.id} search={(p) => `${p.name} ${p.employee_code} ${p.department}`} noun="people" empty={{ title: 'Nobody here' }} />
    </div>
  );
}

function Person({ p, onClose, onSaved }: { p: PersonBalance; onClose: () => void; onSaved: () => void }) {
  const me = useMe();
  const [version, setVersion] = useState(0);
  const mayAdjust = me.permissions.includes('leave.adjust') && (p.id !== me.id || me.role === 'admin') && p.balances.length > 0;
  return (
    <Card title={p.name} sub={p.department} action={<Button size="sm" onClick={onClose}>Close</Button>}>
      <div className="space-y-4">
        <BalanceCards balances={p.balances} />
        {mayAdjust && <Adjust key={version} p={p} onSaved={() => { setVersion(version + 1); onSaved(); }} />}
        <LeaveHistory key={`history ${version}`} path={`/leave/people/${p.id}/ledger`} />
      </div>
    </Card>
  );
}

function Adjust({ p, onSaved }: { p: PersonBalance; onSaved: () => void }) {
  const toast = useToast();
  const [key] = useState(formKey);
  const [add, setAdd] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    setBusy(true);
    setErr('');
    try {
      await api(`/leave/people/${p.id}/adjust`, {
        method: 'POST',
        body: { type_id: Number(f.type_id), add, days: f.days, effective_on: f.effective_on, expires_on: (add && f.expires_on) || null, reason: f.reason, key },
      });
      toast('Saved');
      onSaved();
    } catch (x) {
      setErr(errorText(x, 'Could not save.'));
      setBusy(false);
    }
  }
  return (
    <form onSubmit={send} className="flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 p-3 text-sm">
      <label><span className="label">What</span>
        <select className="input" value={add ? 'add' : 'take'} onChange={(e) => setAdd(e.target.value === 'add')}><option value="add">Add days</option><option value="take">Take days</option></select>
      </label>
      <label><span className="label">Type</span><select name="type_id" className="input">{p.balances.map((b) => <option key={b.type_id} value={b.type_id}>{b.name}</option>)}</select></label>
      <label><span className="label">Days</span><input name="days" type="number" min="0.01" step="0.01" required className="input w-24" /></label>
      <label><span className="label">From</span><input name="effective_on" type="date" defaultValue={todayIST()} required className="input" /></label>
      {add && <label><span className="label">Last day (if any)</span><input name="expires_on" type="date" className="input" /></label>}
      <label className="min-w-[12rem] flex-1"><span className="label">Why (the employee sees this)</span><input name="reason" required minLength={3} maxLength={300} className="input" /></label>
      <Button type="submit" variant="primary" disabled={busy}>Save</Button>
      {err && <p role="alert" className="w-full text-red-700">{err}</p>}
    </form>
  );
}
