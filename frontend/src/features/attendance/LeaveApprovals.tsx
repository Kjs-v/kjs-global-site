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
import LeaveDocuments from './LeaveDocuments';
import type { LeaveRequest } from './api';
import { halfLabel, leaveStatus, nDays, splitProblem, splitText } from './leave';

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
  const forMe = (r: LeaveRequest) => r.can_decide || (r.cancel_asked && r.can_decide_cancel);
  const mine = rows.filter(forMe);
  const others = rows.filter((r) => !forMe(r));
  return (
    <section className="space-y-3">
      <h2 className="text-base font-bold text-portal-ink">Leave requests ({mine.length})</h2>
      {!mine.length && <EmptyState tone="done" title="No leave waiting for you" text="Leave requests you decide show here." />}
      {mine.map((l) => <Request key={rowKey(l)} l={l} onDone={load} />)}
      {others.length > 0 && (
        <>
          <h3 className="pt-2 text-sm font-semibold text-slate-600">Waiting for their manager ({others.length})</h3>
          {others.map((l) => <Request key={rowKey(l)} l={l} onDone={load} />)}
        </>
      )}
    </section>
  );
}

// A new row (buttons free, HR's split filled in again) when the request moved on or other days are short now
const rowKey = (l: LeaveRequest) => `${l.id} ${l.stage} ${l.waiting_for} ${l.split?.short ?? 0}`;

function Request({ l, onDone }: { l: LeaveRequest; onDone: () => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState<'reject' | 'reassign' | 'cancel' | 'keep' | null>(null);
  const short = l.can_decide && l.stage === 'hr' ? l.split?.short ?? 0 : 0; // the balance does not cover these days
  const [unpaid, setUnpaid] = useState(String(short));
  const [advance, setAdvance] = useState('0');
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
      onDone(); // it may have changed meanwhile: show how it is now
    }
  }
  function decide(approve: boolean) {
    const split = approve && short > 0 ? { unpaid: Number(unpaid), advance: Number(advance) } : {};
    const wrong = approve && short > 0 ? splitProblem(short, Number(unpaid), Number(advance)) : null;
    if (wrong) return setErr(wrong);
    void send('', { approve, step: l.stage, ...split, ...(approve ? {} : { rejection_reason: reason.trim() }) },
      approve ? (l.stage === 'manager' ? 'Approved. HR decides next.' : 'Leave approved') : 'Leave rejected');
  }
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
          <p className="text-xs text-slate-500">{l.type_name} · {l.working_days} working {l.working_days === 1 ? 'day' : 'days'}</p>
        </div>
        <div>
          <span className="font-medium text-slate-800">{fmtDay(l.start_date)}{l.start_date !== l.end_date && ` to ${fmtDay(l.end_date)}`}</span>
          {l.is_half_day && <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{halfLabel(l.half_day_session)}</span>}
          <p className="text-xs text-slate-500">{l.can_decide || l.cancel_asked ? leaveStatus(l) : `Waiting for ${l.waiting_for}`}</p>
        </div>
        <span className="max-w-sm break-words text-slate-500">“{l.reason}”</span>
        <span className="ml-auto flex gap-2">
          {l.can_decide && <Button size="sm" variant="primary" disabled={busy} onClick={() => decide(true)}>Approve<span className="sr-only"> {l.user_name}</span></Button>}
          {l.can_decide && <Button size="sm" disabled={busy} onClick={() => setAsking('reject')}>Reject<span className="sr-only"> {l.user_name}</span></Button>}
          {l.cancel_asked && l.can_decide_cancel && <Button size="sm" variant="primary" disabled={busy} onClick={() => setAsking('cancel')}>Cancel the leave<span className="sr-only"> of {l.user_name}</span></Button>}
          {l.cancel_asked && l.can_decide_cancel && <Button size="sm" disabled={busy} onClick={() => setAsking('keep')}>Keep it<span className="sr-only">: {l.user_name}</span></Button>}
          {l.can_reassign && <Button size="sm" disabled={busy} onClick={askWho}>Give to someone else<span className="sr-only">: {l.user_name}</span></Button>}
        </span>
      </div>
      {l.replaces_id != null && <p className="text-xs text-slate-500">New dates: the approved leave stays until HR approves these.</p>}
      {splitText(l.split) && <p className="text-xs text-amber-700">{splitText(l.split)}</p>}
      {short > 0 && (
        <fieldset className="flex flex-wrap items-end gap-2">
          <legend className="text-xs text-slate-600">The balance does not cover {nDays(short)}. How are they paid?</legend>
          <label><span className="label">Unpaid</span><input type="number" min="0" step="0.01" className="input w-24" value={unpaid} onChange={(e) => setUnpaid(e.target.value)} /></label>
          <label><span className="label">Advance</span><input type="number" min="0" step="0.01" className="input w-24" value={advance} onChange={(e) => setAdvance(e.target.value)} /></label>
        </fieldset>
      )}
      <LeaveDocuments leave={l} />
      <LeaveSteps steps={l.steps} />
      {asking && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault();
          if (asking === 'reject') decide(false);
          else if (asking === 'cancel' || asking === 'keep') void send('/cancel', { approve: asking === 'cancel', reason: reason.trim() }, asking === 'cancel' ? 'Leave cancelled' : 'The leave stays');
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
          <Button size="sm" type="submit" variant="primary" disabled={busy || !enough || (asking === 'reassign' && !to)}>{{ reject: 'Reject', reassign: 'Give', cancel: 'Cancel the leave', keep: 'Keep the leave' }[asking]}</Button>
          <Button size="sm" disabled={busy} onClick={() => { setAsking(null); setReason(''); }}>Cancel</Button>
        </form>
      )}
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
    </div>
  );
}
