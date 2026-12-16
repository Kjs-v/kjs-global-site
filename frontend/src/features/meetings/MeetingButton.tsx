'use client';
// The attendance page's Meeting button: start one (kind, what about / with whom), or end it with its minutes.
import { useState, type FormEvent } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { useNow } from '@/shared/lib/now';
import { breakClock } from '@/features/breaks/breaks';
import { KIND_LABEL, type MeetingKind, type OpenMeeting } from './meetings';

type Msg = { ok: boolean; text: string } | null;

function Clock({ since }: { since: string }) {
  return <>{breakClock(since, useNow())}</>;
}

function Modal({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" role="dialog" aria-label={title}>
      <div className="card w-full max-w-lg p-6 space-y-4 shadow-2xl">
        <h3 className="border-b pb-2 text-lg font-bold text-slate-900">{title}</h3>
        {children}
      </div>
    </div>
  );
}

/** `meeting`: the open one (from the "today" answer); `canStart`: checked in, not on a break, meetings on. */
export function MeetingButton<T>({
  meeting, canStart, busy, onDone, setMsg,
}: {
  meeting: OpenMeeting | null | undefined;
  canStart: boolean;
  busy: boolean;
  onDone: (today: T) => void;
  setMsg: (msg: Msg) => void;
}) {
  const [open, setOpen] = useState<'start' | 'end' | null>(null);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [mom, setMom] = useState('');

  async function send(path: string, body: Record<string, string>, done: string) {
    setSaving(true);
    setErr(null);
    try {
      onDone(await api<T>(path, { method: 'POST', body }));
      setMsg({ ok: true, text: done });
      setOpen(null);
      setMom('');
    } catch (e) {
      setErr(errorText(e, 'Could not save the meeting. Please try again.'));
    } finally {
      setSaving(false);
    }
  }

  function start(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    send('/attendance/meeting/start', { kind: f.kind, title: f.title },
      'Meeting started. Your laptop will not lock. Press End meeting when it is over.');
  }

  function end(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    send('/attendance/meeting/end', { mom }, 'Meeting ended. Its minutes are saved.');
  }

  return (
    <>
      {meeting ? (
        <button
          type="button"
          onClick={() => { setErr(null); setOpen('end'); }}
          disabled={busy}
          title={meeting.title}
          className="rounded border border-blue-300 bg-blue-50 px-3.5 py-1.5 text-xs font-semibold text-blue-800 shadow-2xs hover:bg-blue-100 disabled:opacity-60"
        >
          End meeting (<Clock since={meeting.since} />)
        </button>
      ) : canStart ? (
        <button
          type="button"
          onClick={() => { setErr(null); setOpen('start'); }}
          disabled={busy}
          title="Online or offline: your laptop will not lock during the meeting"
          className="rounded border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs hover:bg-slate-50 disabled:opacity-60"
        >
          👥 Meeting
        </button>
      ) : null}

      {open === 'start' && (
        <Modal title="Start a meeting">
          <form method="post" onSubmit={start} className="space-y-4 text-sm">
            <div>
              <label className="label" htmlFor="meeting-kind">Type</label>
              <select id="meeting-kind" name="kind" required className="input" defaultValue="office">
                {(Object.keys(KIND_LABEL) as MeetingKind[]).map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="meeting-title">What about, or with whom</label>
              <input id="meeting-title" name="title" required maxLength={200} className="input" placeholder="Weekly sales review with Rahul" />
            </div>
            <p className="text-xs text-slate-500">
              Your laptop is not tracked and does not lock until you end the meeting. You write the minutes when it ends.
            </p>
            {err && <p className="text-xs text-red-700">{err}</p>}
            <div className="flex justify-end gap-2 border-t pt-2">
              <button type="button" onClick={() => setOpen(null)} className="btn-ghost py-1.5">Cancel</button>
              <button type="submit" disabled={saving} className="btn-dark py-1.5">Start meeting</button>
            </div>
          </form>
        </Modal>
      )}

      {open === 'end' && meeting && (
        <Modal title="End the meeting">
          <form method="post" onSubmit={end} className="space-y-4 text-sm">
            <p className="text-xs text-slate-600">{KIND_LABEL[meeting.kind]}: {meeting.title}</p>
            <div>
              <label className="label" htmlFor="meeting-mom">Minutes of meeting (MoM)</label>
              <textarea
                id="meeting-mom"
                required
                rows={6}
                maxLength={5000}
                value={mom}
                onChange={(e) => setMom(e.target.value)}
                className="input"
                placeholder="What was discussed, what was decided, who does what next."
              />
            </div>
            {err && <p className="text-xs text-red-700">{err}</p>}
            <div className="flex justify-end gap-2 border-t pt-2">
              <button type="button" onClick={() => setOpen(null)} className="btn-ghost py-1.5">Not yet</button>
              <button type="submit" disabled={saving} className="btn-dark py-1.5">End meeting</button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
