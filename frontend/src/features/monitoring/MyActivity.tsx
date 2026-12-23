'use client';
// My activity: my own day as the laptop-monitoring server measured it (worked, active, idle, top apps and sites),
// and my meetings and breaks that day with their total time (from the attendance app; 22 Dec).
// Everyone may see their own day; nothing here is anyone else's.
import { useCallback, useEffect, useRef, useState } from 'react';
import { EmptyState, PageTitle, todayIST } from '@/shared/ui/ui';
import { useMe } from '@/shared/lib/me';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { api, ApiFailure } from '@/shared/lib/api';
import { canSee } from '@/shared/lib/modules';
import { minutes, type DayReport } from './monitoring';
import { canStartBreak, type BreakDay } from '@/features/breaks/breaks';
import { duration, KIND_LABEL, type MeetingList } from '@/features/meetings/meetings';

// A meeting's clock time in India time ("10:30 am")
const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });

/** My activity: the page /employee/monitoring, and the panel on Today (?open=activity). */
export default function MyActivity() {
  const me = useMe();
  const on = canSee(me, 'monitoring');
  const [day, setDay] = useState(todayIST());
  const [r, setR] = useState<DayReport | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [none, setNone] = useState(false);
  const load = useCallback(() => {
    setErr(null); setNone(false); setR(null);
    api<DayReport>(`/monitoring/me/today?date=${day}`).then(setR).catch((e) => {
      if (e instanceof ApiFailure && e.status === 404) setNone(true); // no laptop enrolled yet
      else setErr(e);
    });
  }, [day]);
  useEffect(() => { if (on) load(); }, [on, load]);

  // My meetings that day (from the attendance app, not the laptop). Always my own id: without it a manager or an
  // admin would get the team's meetings too.
  const meetingsOn = canSee(me, 'meetings');
  const [mt, setMt] = useState<MeetingList | null>(null);
  const [mtErr, setMtErr] = useState<unknown>(null);
  const loadMeetings = useCallback(() => {
    setMtErr(null); setMt(null);
    api<MeetingList>(`/attendance/meetings?start=${day}&end=${day}&user_id=${me.id}`).then(setMt).catch(setMtErr);
  }, [day, me.id]);
  useEffect(() => { if (on && meetingsOn) loadMeetings(); }, [on, meetingsOn, loadMeetings]);

  // My breaks that day. Asked for even with breaks switched off: a day that has some still shows them.
  const [br, setBr] = useState<BreakDay | null>(null);
  const [brErr, setBrErr] = useState<unknown>(null);
  const brAsk = useRef(0); // only the latest answer counts: the day may have been changed again meanwhile
  const loadBreaks = useCallback(() => {
    const ask = ++brAsk.current;
    setBrErr(null); setBr(null);
    api<BreakDay>(`/attendance/breaks?day=${day}`)
      .then((d) => { if (ask === brAsk.current) setBr(d); })
      .catch((e) => { if (ask === brAsk.current) setBrErr(e); });
  }, [day]);
  useEffect(() => { if (on) loadBreaks(); }, [on, loadBreaks]);
  const breaksOn = canStartBreak(me) || (br !== null && br.breaks.length > 0);

  if (!on) return <EmptyState title="Employee Monitoring is not switched on yet" />;
  return (
    <div className="space-y-6">
      <PageTitle title="My activity" sub="Your working time as your laptop recorded it. Only you and your manager see this.">
        <input type="date" className="input" value={day} max={todayIST()} onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Day" />
      </PageTitle>
      {err ? <LoadError error={err} onRetry={load} /> : none ? (
        <EmptyState title="No laptop data yet" text="Your activity shows here once your laptop is set up for monitoring." />
      ) : !r ? <Loading /> : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            <Figure label="Worked" value={minutes(r.worked_min)} />
            <Figure label="Active" value={minutes(r.active_min)} />
            <Figure label="Idle" value={minutes(r.idle_min)} />
            <Figure label="Productive" value={r.productive_pct === null ? '-' : `${Math.round(r.productive_pct)}%`} />
            {meetingsOn && <Figure label="In meetings" value={mt ? duration(mt.total_minutes) : '…'} />}
            {breaksOn && <Figure label="On break" value={br ? duration(br.total_minutes) : '…'} />}
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <Top title="Top apps" rows={r.top_apps ?? []} />
            <Top title="Top websites" rows={r.top_sites ?? []} />
          </div>
        </>
      )}
      {/* Shown with or without laptop data: meetings come from the attendance app */}
      {meetingsOn && <Meetings list={mt} err={mtErr} onRetry={loadMeetings} />}
      {breaksOn && <Breaks list={br} err={brErr} onRetry={loadBreaks} />}
    </div>
  );
}

function Meetings({ list, err, onRetry }: { list: MeetingList | null; err: unknown; onRetry: () => void }) {
  if (err) return <LoadError error={err} onRetry={onRetry} />;
  if (!list) return <Loading />;
  return (
    <section className="card p-4 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">In meetings</h2>
        <p className="text-2xl font-bold">{duration(list.total_minutes)}</p>
      </div>
      <p className="mt-1 text-xs text-slate-500">
        The laptop isn&apos;t tracked during a meeting, so this time is not in Active or Idle; it counts as productive.
      </p>
      {list.meetings.length === 0 ? <p className="mt-3 text-slate-500">No meetings this day.</p> : (
        <ul className="mt-3 divide-y divide-slate-100">
          {[...list.meetings].reverse().map((m) => (
            <li key={m.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
              <span className="min-w-0">
                <span className="font-medium">{m.title}</span>
                <span className="text-slate-500"> · {KIND_LABEL[m.kind]}</span>
              </span>
              <span className="whitespace-nowrap text-slate-600">
                {clock(m.started_at)} – {m.ended_at ? clock(m.ended_at) : 'now'} · <b>{duration(m.minutes)}</b>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Breaks({ list, err, onRetry }: { list: BreakDay | null; err: unknown; onRetry: () => void }) {
  if (err) return <LoadError error={err} onRetry={onRetry} />;
  if (!list) return <Loading />;
  return (
    <section className="card p-4 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">On break</h2>
        <p className="text-2xl font-bold">{duration(list.total_minutes)}</p>
      </div>
      <p className="mt-1 text-xs text-slate-500">
        The laptop isn&apos;t tracked during a break, so this time is not in Worked, Active or Idle.
      </p>
      {list.breaks.length === 0 ? <p className="mt-3 text-slate-500">No breaks this day. On a night shift, breaks are listed under the day you checked in.</p> : (
        <ul className="mt-3 divide-y divide-slate-100">
          {list.breaks.map((b) => (
            <li key={b.started_at} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
              <span className="text-slate-600">{clock(b.started_at)} – {b.ended_at ? clock(b.ended_at) : 'now'}</span>
              <b className="whitespace-nowrap text-slate-600">{duration(b.minutes)}</b>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="card p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-bold">{value}</p>
    </div>
  );
}

function Top({ title, rows }: { title: string; rows: { name: string; minutes: number }[] }) {
  return (
    <section className="card p-4 text-sm">
      <h2 className="mb-2 font-semibold">{title}</h2>
      {rows.length === 0 ? <p className="text-slate-500">Nothing recorded.</p> : (
        <ul className="space-y-1">
          {rows.slice(0, 10).map((x) => (
            <li key={x.name} className="flex justify-between gap-3"><span className="truncate">{x.name}</span><span className="text-slate-500">{minutes(x.minutes)}</span></li>
          ))}
        </ul>
      )}
    </section>
  );
}
