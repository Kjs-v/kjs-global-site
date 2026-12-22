'use client';
// The Meetings page (/employee/meetings): meetings in a date range (mine, and my team's for a manager; everyone's
// for an admin), minutes still to write, and meetings past the approval mark waiting for my decision.
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import { addDays, todayIST } from '@/shared/ui/ui';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import CloseBar from '@/shared/ui/CloseBar';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import { duration, END_LABEL, KIND_LABEL, type Meeting, type MeetingList } from './meetings';

const when = (iso: string) =>
  new Date(iso).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });

function MomForm({ meeting, minChars, onSaved }: { meeting: Meeting; minChars: number; onSaved: () => void }) {
  const [mom, setMom] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    setErr(null);
    try {
      await api(`/attendance/meetings/${meeting.id}/mom`, { method: 'POST', body: { mom } });
      onSaved();
    } catch (e) {
      setErr(errorText(e, 'Could not save the minutes.'));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mt-2 space-y-2">
      <textarea
        rows={4}
        maxLength={5000}
        value={mom}
        onChange={(e) => setMom(e.target.value)}
        className="input text-xs"
        aria-label={`Minutes of ${meeting.title}`}
        placeholder={`What was discussed and decided (at least ${minChars} characters)`}
      />
      {err && <p className="text-xs text-red-700">{err}</p>}
      <button type="button" onClick={save} disabled={saving || mom.trim().length < minChars} className="btn-dark py-1 text-xs">
        Save minutes
      </button>
    </div>
  );
}

function Decide({ meeting, onDone }: { meeting: Meeting; onDone: () => void }) {
  const [comment, setComment] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function decide(decision: 'approved' | 'rejected') {
    setSaving(true);
    setErr(null);
    try {
      await api(`/attendance/meetings/${meeting.id}/decision`, { method: 'POST', body: { decision, comment: comment || null } });
      onDone();
    } catch (e) {
      setErr(errorText(e, 'Could not save the decision.'));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <input
        value={comment}
        maxLength={500}
        onChange={(e) => setComment(e.target.value)}
        className="input w-64 py-1 text-xs"
        placeholder="Comment (optional)"
        aria-label="Comment"
      />
      <button type="button" disabled={saving} onClick={() => decide('approved')} className="btn-dark py-1 text-xs">Approve</button>
      <button type="button" disabled={saving} onClick={() => decide('rejected')} className="btn-ghost py-1 text-xs text-red-700">Reject</button>
      {err && <p className="w-full text-xs text-red-700">{err}</p>}
    </div>
  );
}

function Row({ m, showName, minChars, reload }: { m: Meeting; showName: boolean; minChars: number; reload: () => void }) {
  const note = END_LABEL[m.end_source] ?? '';
  return (
    <li className="border-b border-slate-100 py-3">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm">
        {showName && <span className="font-semibold text-slate-900">{m.name}</span>}
        <span className="text-slate-800">{m.title}</span>
        <span className="text-xs text-slate-500">{KIND_LABEL[m.kind] ?? m.kind}</span>
        <span className="text-xs text-slate-500">
          {when(m.started_at)}{m.ended_at ? ` – ${when(m.ended_at)}` : ' – now'} · {duration(m.minutes)}
        </span>
        {note && <span className="text-xs text-slate-500">({note})</span>}
        {m.approval === 'pending' && <span className="rounded bg-amber-100 px-1.5 text-xs text-amber-900">Waiting for approval</span>}
        {m.approval === 'approved' && <span className="rounded bg-emerald-100 px-1.5 text-xs text-emerald-900">Approved</span>}
        {m.approval === 'rejected' && <span className="rounded bg-red-100 px-1.5 text-xs text-red-800">Rejected</span>}
        {m.mom_pending && <span className="rounded bg-amber-100 px-1.5 text-xs text-amber-900">Minutes to write</span>}
      </div>
      {m.decision_comment && <p className="mt-1 text-xs text-slate-500">Comment: {m.decision_comment}</p>}
      {m.mom && <p className="mt-1 whitespace-pre-wrap text-xs text-slate-700">{m.mom}</p>}
      {m.mom_pending && m.mine && <MomForm meeting={m} minChars={minChars} onSaved={reload} />}
    </li>
  );
}

export function MeetingsPage() {
  const attendanceOn = canSee(useMe(), 'attendance'); // × goes there only when it is on for me
  const [start, setStart] = useState(() => addDays(todayIST(), -29));
  const [end, setEnd] = useState(() => todayIST());
  const [data, setData] = useState<MeetingList | null>(null);
  const [err, setErr] = useState<unknown>(null);

  const load = useCallback(() => {
    api<MeetingList>(`/attendance/meetings?start=${start}&end=${end}`)
      .then((d) => { setData(d); setErr(null); })
      .catch(setErr);
  }, [start, end]);

  useEffect(load, [load]);

  const others = data?.meetings.some((m) => !m.mine) ?? false;
  const mine = data?.meetings.filter((m) => m.mine && m.mom_pending) ?? [];

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      {/* A tab of Attendance: × goes back to it (22 Dec), or to Today when attendance is switched off (modules.ini) */}
      <CloseBar title="Meetings" backLabel={attendanceOn ? 'Attendance' : 'Today'} backTo={attendanceOn ? '/employee/attendance' : '/employee/dashboard'}
        sub="Online and offline meetings. The laptop is not tracked and does not lock in a meeting, and the time counts as productive.">
        <div className="flex flex-wrap items-end gap-2 text-xs">
          <label>From <input type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} className="input py-1" /></label>
          <label>To <input type="date" value={end} min={start} max={todayIST()} onChange={(e) => setEnd(e.target.value)} className="input py-1" /></label>
        </div>
      </CloseBar>

      {err != null && <LoadError error={err} onRetry={load} />}

      {data && data.waiting.length > 0 && (
        <section className="card p-4">
          <h2 className="text-sm font-bold text-slate-900">Waiting for your approval ({data.waiting.length})</h2>
          <p className="text-xs text-slate-500">
            These meetings went past {duration(data.approval_after_minutes)}. Rejected: only the first{' '}
            {duration(data.approval_after_minutes)} count as a meeting.
          </p>
          <ul>
            {data.waiting.map((m) => (
              <li key={m.id} className="border-b border-slate-100 py-3 text-sm">
                <span className="font-semibold">{m.name}</span> · {m.title} · {KIND_LABEL[m.kind] ?? m.kind} ·{' '}
                {when(m.started_at)} · {duration(m.minutes)}
                <Decide meeting={m} onDone={load} />
              </li>
            ))}
          </ul>
        </section>
      )}

      {mine.length > 0 && (
        <p className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          {mine.length === 1 ? 'One of your meetings needs' : `${mine.length} of your meetings need`} its minutes.
        </p>
      )}

      {data && (
        <section className="card p-4">
          <div className="flex items-baseline justify-between">
            <h2 className="text-sm font-bold text-slate-900">{data.meetings.length} meetings</h2>
            <p className="text-xs text-slate-500">
              {duration(data.total_minutes)} in all{data.mom_pending ? ` · ${data.mom_pending} without minutes` : ''}
            </p>
          </div>
          {data.meetings.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">No meetings in these days.</p>
          ) : (
            <ul>
              {data.meetings.map((m) => (
                <Row key={m.id} m={m} showName={others} minChars={data.mom_min_chars} reload={load} />
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
