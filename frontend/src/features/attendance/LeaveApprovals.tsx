'use client';
// Leave waiting for me: my people's requests (I am their manager), and HR's step with leave.approve_hr. HR also sees
// requests still at the manager step, to give that step to someone else when the manager is away. The server decides
// what I may do (can_decide, can_reassign). Used on Leave to approve, All approvals and Team attendance.
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, type Colleague } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { approvalsChanged } from '@/shared/lib/portal-session';
import { useOnUpdate } from '@/shared/lib/updates';
import Loading from '@/shared/ui/Loading';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { Button, EmptyState, fmtDay } from '@/shared/ui/ui';
import LeaveSteps from './LeaveSteps';
import type { LeaveRequest } from './api';
import { halfLabel, leaveStatus } from './leave';

/** `hideEmpty`: nothing at all when nothing waits (a section on someone else's page). */
export default function LeaveApprovals({ hideEmpty = false }: { hideEmpty?: boolean }) {
  const me = useMe();
  const [rows, setRows] = useState<LeaveRequest[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const latest = useRef(0); // only the newest answer counts
  const load = useCallback(() => {
    const mine = ++latest.current;
    api<LeaveRequest[]>('/attendance/leaves/approvals')
      .then((r) => { if (mine === latest.current) { setRows(r); setErr(null); } })
      .catch((e) => { if (mine === latest.current) setErr(e); });
  }, []);
  useEffect(() => { load(); }, [load]);
  useOnUpdate(me.id, (u) => u.leave_waiting ?? 0, load);

  if (err) return <LoadError error={err} onRetry={load} />;
  if (!rows) return hideEmpty ? null : <Loading />;
  if (!rows.length && hideEmpty) return null;
  const mine = rows.filter((r) => r.can_decide);
  const others = rows.filter((r) => !r.can_decide);
  return (
    <section className="space-y-3">
      <h2 className="text-base font-bold text-portal-ink">Leave requests ({mine.length})</h2>
      {!mine.length && <EmptyState tone="done" title="No leave waiting for you" text="Leave requests you decide show here." />}
      {mine.map((l) => <Request key={`${l.id} ${l.stage}`} l={l} onDone={load} />)}
      {others.length > 0 && (
        <>
          <h3 className="pt-2 text-sm font-semibold text-slate-600">Waiting for their manager ({others.length})</h3>
          {others.map((l) => <Request key={`${l.id} ${l.stage}`} l={l} onDone={load} />)}
        </>
      )}
    </section>
  );
}

function Request({ l, onDone }: { l: LeaveRequest; onDone: () => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState<'reject' | 'reassign' | null>(null);
  const [reason, setReason] = useState('');
  const [to, setTo] = useState('');
  const [people, setPeople] = useState<Colleague[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  async function send(path: string, body: unknown, done: string) {
    setBusy(true);
    setErr('');
    try {
      await api(`/attendance/leaves/approvals/${l.id}${path}`, { method: 'POST', body });
      toast(done);
      approvalsChanged();
      onDone();
    } catch (e) {
      setErr(errorText(e, 'Could not save.'));
      setBusy(false);
    }
  }
  const decide = (approve: boolean) => send('', { approve, step: l.stage, ...(approve ? {} : { rejection_reason: reason.trim() }) },
    approve ? (l.stage === 'manager' ? 'Approved. HR decides next.' : 'Leave approved') : 'Leave rejected');
  function askWho() {
    setAsking('reassign');
    if (!people.length) api<Colleague[]>('/employee/colleagues').then(setPeople).catch((e) => setErr(errorText(e, 'Could not load the names.')));
  }
  const enough = reason.trim().length >= 3;
  return (
    <div className="card space-y-2 p-4 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-[12rem]">
          <span className="font-semibold text-slate-900">{l.user_name}</span>
          <p className="text-xs text-slate-500"><span className="capitalize">{l.leave_type}</span> leave · {l.working_days} working {l.working_days === 1 ? 'day' : 'days'}</p>
        </div>
        <div>
          <span className="font-medium text-slate-800">{fmtDay(l.start_date)}{l.start_date !== l.end_date && ` to ${fmtDay(l.end_date)}`}</span>
          {l.is_half_day && <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{halfLabel(l.half_day_session)}</span>}
          <p className="text-xs text-slate-500">{l.can_decide ? leaveStatus(l) : `Waiting for ${l.waiting_for}`}</p>
        </div>
        <span className="max-w-sm break-words text-slate-500">“{l.reason}”</span>
        <span className="ml-auto flex gap-2">
          {l.can_decide && <Button size="sm" variant="primary" disabled={busy} onClick={() => decide(true)}>Approve<span className="sr-only"> {l.user_name}</span></Button>}
          {l.can_decide && <Button size="sm" disabled={busy} onClick={() => setAsking('reject')}>Reject<span className="sr-only"> {l.user_name}</span></Button>}
          {l.can_reassign && <Button size="sm" disabled={busy} onClick={askWho}>Give to someone else<span className="sr-only">: {l.user_name}</span></Button>}
        </span>
      </div>
      <LeaveSteps steps={l.steps} />
      {asking && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault();
          if (asking === 'reject') void decide(false);
          else void send('/reassign', { user_id: Number(to), reason: reason.trim() }, 'Given to someone else');
        }}>
          {asking === 'reassign' && (
            <label><span className="label">Who decides instead</span>
              <select required className="input w-auto" value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">Pick a person</option>
                {people.filter((p) => p.id !== l.user_id).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
          )}
          <label className="min-w-[14rem] flex-1"><span className="label">{asking === 'reject' ? 'Why are you rejecting it?' : 'Why?'}</span>
            <input autoFocus required minLength={3} maxLength={255} className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <Button size="sm" type="submit" variant="primary" disabled={busy || !enough || (asking === 'reassign' && !to)}>{asking === 'reject' ? 'Reject' : 'Give'}</Button>
          <Button size="sm" disabled={busy} onClick={() => { setAsking(null); setReason(''); }}>Cancel</Button>
        </form>
      )}
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
    </div>
  );
}
