'use client';
// Giving days: the day balances start, what the next run would give (nothing is saved), how the last one went, and a
// special credit for many people at once.
import { useState } from 'react';
import { api } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import DataTable from '@/shared/ui/DataTable';
import Loading from '@/shared/ui/Loading';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { addDays, Button, Card, fmtDay, todayIST } from '@/shared/ui/ui';
import { formKey, type LeaveType, type People, type Preview, type Run } from './api';
import { useLoad } from './useLoad';

export default function LeaveRuns() {
  const me = useMe();
  const manage = me.permissions.includes('leave.manage');
  const { data, err, load } = useLoad<{ go_live: string | null; live: boolean }>('/leave/settings');
  const last = useLoad<Run | null>('/leave/runs/last');
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-4">
      <GoLive data={data} manage={manage} onSaved={load} />
      <Card title="Last run" sub="Days are given by themselves every day. Someone it failed for is tried again within minutes.">
        {last.err ? <LoadError error={last.err} onRetry={last.load} /> : !last.data ? <p className="text-sm text-slate-500">It has not run yet.</p> : (
          <div className="text-sm">
            <p>{fmtDay(last.data.day, true)}: {last.data.days} days given to {last.data.people} people looked at, in {last.data.credits} credits.</p>
            {last.data.failed.length > 0 && <p role="alert" className="mt-1 text-red-700">It failed for {last.data.failed.map((f) => f.name).join(', ')}.</p>}
          </div>
        )}
      </Card>
      {manage && data.go_live && <Next live={data.live} onRun={last.load} />}
      {me.permissions.includes('leave.adjust') && data.live && <Grant />}
    </div>
  );
}

function GoLive({ data, manage, onSaved }: { data: { go_live: string | null; live: boolean }; manage: boolean; onSaved: () => void }) {
  const toast = useToast();
  const [day, setDay] = useState(data.go_live ?? '');
  const [err, setErr] = useState('');
  async function save(e: React.FormEvent) {
    e.preventDefault();
    setErr('');
    try {
      await api('/leave/settings', { method: 'PUT', body: { go_live: day } });
      toast('Saved');
      onSaved();
    } catch (x) {
      setErr(errorText(x, 'Could not save.'));
    }
  }
  return (
    <Card title="The day balances start" sub="Everyone starts at 0 that day and gets their first days. Leave asked for before it never touches a balance. It can't change once it has come.">
      {data.live || !manage ? <p className="text-sm font-semibold">{data.go_live ? fmtDay(data.go_live, true) : 'Not set yet'}</p> : (
        <form onSubmit={save} className="flex flex-wrap items-end gap-3 text-sm">
          <label><span className="label">Date</span><input type="date" required min={addDays(todayIST(), 1)} value={day} onChange={(e) => setDay(e.target.value)} className="input" /></label>
          <Button type="submit" variant="primary">Save</Button>
          {err && <p role="alert" className="text-red-700">{err}</p>}
        </form>
      )}
    </Card>
  );
}

function Next({ live, onRun }: { live: boolean; onRun: () => void }) {
  const toast = useToast();
  const [data, setData] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  async function go(run: boolean) {
    setBusy(true);
    setErr('');
    try {
      if (run) {
        const r = await api<Run>('/leave/runs', { method: 'POST' });
        toast(`${r.days} days given`);
        setData(null);
        onRun();
      } else setData(await api<Preview>('/leave/runs/preview'));
    } catch (x) {
      setErr(errorText(x, 'Could not do it.'));
    }
    setBusy(false);
  }
  return (
    <Card title="The next run" sub="See who would get what. Nothing is saved until it runs." action={(
      <span className="flex gap-2"><Button size="sm" disabled={busy} onClick={() => void go(false)}>Preview the run</Button>{live && <Button size="sm" variant="primary" disabled={busy} onClick={() => void go(true)}>Run now</Button>}</span>
    )}>
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      {data && (
        <div className="space-y-3 text-sm">
          <p>On {fmtDay(data.day, true)}:</p>
          {data.no_policy.length > 0 && <p className="text-amber-700">No policy, so no days: {data.no_policy.join(', ')}.</p>}
          {data.no_joining_date.length > 0 && <p className="text-amber-700">No joining date (counted as here from the first day): {data.no_joining_date.join(', ')}.</p>}
          {data.failed.length > 0 && <p className="text-red-700">It would fail for {data.failed.map((f) => f.name).join(', ')}.</p>}
          <DataTable rows={data.rows} rowKey={(r) => `${r.user_id} ${r.type} ${r.until}`} search={(r) => `${r.name} ${r.type}`} noun="credits" empty={{ title: 'Nothing is due' }}
            columns={[
              { label: 'Name', cell: (r) => r.name }, { label: 'Type', cell: (r) => r.type }, { label: 'Days', cell: (r) => r.days },
              { label: 'From', cell: (r) => fmtDay(r.on, true) }, { label: 'Pays for the time until', cell: (r) => fmtDay(r.until, true) },
              { label: 'Last day to use', cell: (r) => (r.ends ? fmtDay(r.ends, true) : 'Carried on') },
            ]} />
        </div>
      )}
    </Card>
  );
}

function Grant() {
  const toast = useToast();
  const types = useLoad<LeaveType[]>('/leave/types');
  const people = useLoad<People>('/leave/people');
  const [key, setKey] = useState(formKey);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setBusy(true);
    setErr('');
    try {
      const r = await api<{ people: number }>('/leave/grants', {
        method: 'POST',
        body: { type_id: Number(f.get('type_id')), days: f.get('days'), effective_on: f.get('effective_on'), expires_on: f.get('expires_on') || null, reason: f.get('reason'), departments: f.getAll('departments'), key },
      });
      toast(`Given to ${r.people} people`);
      form.reset();
      setKey(formKey()); // the next one is a new credit
    } catch (x) {
      setErr(errorText(x, 'Could not save.'));
    }
    setBusy(false);
  }
  return (
    <Card title="A special credit" sub="The same days for everyone, or for some departments.">
      <form onSubmit={send} className="space-y-3 text-sm">
        <div className="flex flex-wrap items-end gap-3">
          <label><span className="label">Type</span><select name="type_id" required className="input">{types.data?.filter((t) => t.paid && !t.archived).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label>
          <label><span className="label">Days each</span><input name="days" type="number" min="0.01" step="0.01" required className="input w-24" /></label>
          <label><span className="label">From</span><input name="effective_on" type="date" required defaultValue={todayIST()} className="input" /></label>
          <label><span className="label">Last day (if any)</span><input name="expires_on" type="date" className="input" /></label>
          <label className="min-w-[12rem] flex-1"><span className="label">Why (everyone sees this)</span><input name="reason" required minLength={3} maxLength={300} className="input" /></label>
        </div>
        <fieldset><legend className="label">Departments (none ticked = everyone)</legend>
          <div className="flex flex-wrap gap-3">{people.data?.departments.map((d) => <label key={d} className="flex items-center gap-1.5"><input type="checkbox" name="departments" value={d} /> {d}</label>)}</div>
        </fieldset>
        {err && <p role="alert" className="text-red-700">{err}</p>}
        <Button type="submit" variant="primary" disabled={busy}>Give the days</Button>
      </form>
    </Card>
  );
}
