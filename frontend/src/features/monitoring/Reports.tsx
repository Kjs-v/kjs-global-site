'use client';
// Employee Monitoring > Reports: everyone's totals for a range of days, by department, to Excel or print.
// The CRM part shows even when the monitoring server is down (Excel then waits: a file must not miss its laptop half).
import Link from 'next/link';
import { useState } from 'react';
import { useToast } from '@/shared/ui/Toast';
import { addDays, fmtDay, todayIST } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { ApiFailure, SAVE_TIMEOUT_MS } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import { minutes } from './monitoring';
import { dayBars, departments, inDepartment, perDay, type ReportPerson, type TeamReport } from './monitoring-report';
import { NUM, PRINT, Productive, TH, useLive } from './shared';

const LINK = {
  down: 'The monitoring server is not answering, so laptop data is missing for now. The rest is complete.',
  not_set_up: 'Employee Monitoring is not connected on this server yet. The rest is complete.',
};
const min = (n: number | null | undefined) => (n ? minutes(n) : '-');

export default function Reports() {
  const toast = useToast();
  const mayDownloadAttendance = useMe().permissions.includes('attendance.download');
  const today = todayIST();
  const [range, setRange] = useState({ from: addDays(today, -6), to: today });
  const [department, setDepartment] = useState('');
  const [busy, setBusy] = useState(false);
  const backwards = range.to < range.from;
  const path = `/monitoring/reports/team?from=${range.from}&to=${range.to}`;
  const { data: r, err, load } = useLive<TeamReport>(path, [], !backwards, undefined, false); // big: again only when asked
  const people = r ? inDepartment(r.people, department) : [];

  async function download() {
    setBusy(true);
    try {
      const q = new URLSearchParams({ from: range.from, to: range.to, ...(department ? { department } : {}) });
      const res = await fetch(`/api/v1/monitoring/reports/team.xlsx?${q}`, { headers: { 'x-requested-with': 'kjs' }, signal: AbortSignal.timeout(SAVE_TIMEOUT_MS) });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.message ?? 'Could not make the file. Try again.');
      const url = URL.createObjectURL(await res.blob());
      const a = Object.assign(document.createElement('a'), { href: url, download: `KJS_Monitoring_${range.from}_${range.to}.xlsx` });
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (e) {
      toast(e instanceof Error && e.name === 'Error' ? e.message : 'Could not make the file. Try again.', 'error');
    } finally {
      setBusy(false);
    }
  }

  const day = (key: 'from' | 'to', label: string) => (
    <label className="text-sm text-slate-600"><span className="mb-1 block">{label}</span>
      <input type="date" className="input w-40" value={range[key]} max={today} onChange={(e) => e.target.value && setRange({ ...range, [key]: e.target.value })} />
    </label>
  );
  return (
    <>
      <div className="flex flex-wrap items-end gap-3 print:hidden">
        {day('from', 'From')}
        {day('to', 'To')}
        <label className="text-sm text-slate-600"><span className="mb-1 block">Department</span>
          <select className="input w-44" value={department} onChange={(e) => setDepartment(e.target.value)}>
            <option value="">All</option>
            {[...new Set([...(r ? departments(r.people) : []), ...(department ? [department] : [])])].map((d) => <option key={d}>{d}</option>)}
          </select>
        </label>
        <div className="ml-auto flex gap-2">
          <button className="btn-dark" disabled={busy || !r || backwards} onClick={download}>{busy ? 'Making the file...' : 'Export Excel'}</button>
          <button className="btn-ghost" disabled={!r} onClick={load}>Refresh</button>
          <button className="btn-ghost" disabled={!r} onClick={() => window.print()}>Print or PDF</button>
        </div>
      </div>
      {backwards ? <p role="alert" className="rounded bg-red-50 px-4 py-2 text-sm text-red-700">The last day is before the first day.</p>
        : !r ? (err ? (err instanceof ApiFailure && err.status === 422 ? <p role="alert" className="rounded bg-red-50 px-4 py-2 text-sm text-red-700">{err.body.message}</p> : <LoadError error={err} onRetry={load} />) : <Loading />)
        : (
          <>
            <p className="text-sm text-slate-600">{fmtDay(r.from, true)} to {fmtDay(r.to, true)}{department && ` · ${department}`}</p>
            {r.sees.attendance && !mayDownloadAttendance && <p className="text-sm text-slate-500 print:hidden">The Excel leaves out attendance: downloading it needs its own permission.</p>}
            {err !== null && <p role="status" className="rounded bg-amber-50 px-4 py-2 text-sm text-amber-900">Could not refresh. This is the last answer. <button className="underline" onClick={load}>Try again</button></p>}
            {r.link !== 'ok' && <p role="status" className="rounded bg-amber-50 px-4 py-2 text-sm text-amber-900">{LINK[r.link]}</p>}
            {r.link === 'ok' && <Chart people={people} />}
            <Table r={r} people={people} />
          </>
        )}
    </>
  );
}

function Chart({ people }: { people: ReportPerson[] }) {
  const bars = dayBars(people);
  if (bars.length === 0) return null;
  const most = Math.max(1, ...bars.map((b) => b.productive + b.other + b.idle));
  const parts = [['productive', 'Productive', 'bg-forest'], ['other', 'Neutral and unproductive', 'bg-slate-400'], ['idle', 'Idle', 'bg-slate-200']] as const;
  return (
    <section className="card p-4">
      <h2 className="font-bold">Average laptop day, hours per person</h2>
      <div className={`mb-3 mt-2 flex flex-wrap gap-4 text-xs text-slate-700 ${PRINT}`}>
        {parts.map(([k, label, color]) => <span key={k} className="flex items-center gap-1.5"><span className={`h-3 w-3 rounded-sm ring-1 ring-inset ring-slate-300 ${color}`} aria-hidden />{label}</span>)}
      </div>
      <ul className={`max-h-96 space-y-2 overflow-y-auto text-sm print:max-h-none ${PRINT}`}>
        {bars.map((b) => (
          <li key={b.id} className="flex items-center gap-3">
            <span className="w-32 shrink-0 truncate" title={b.name}>{b.name}</span>
            <span className="flex h-4 min-w-0 flex-1 gap-0.5">
              {parts.map(([k, label, color]) => b[k] > 0 && <span key={k} title={`${label}: ${minutes(b[k])}`} className={`h-4 rounded-sm ${color}`} style={{ width: `${(b[k] / most) * 100}%` }} />)}
            </span>
            <span className="w-24 shrink-0 text-right tabular-nums">{minutes(b.productive + b.other + b.idle)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Table({ r, people }: { r: TeamReport; people: ReportPerson[] }) {
  const laptops = r.link === 'ok';
  const head = (names: string[]) => names.map((n) => <th key={n} className={`${TH} text-right`}>{n}</th>);
  return (
    <section className="card">
      <h2 className="border-b px-4 py-3 font-bold">Everyone in one table</h2>
      {people.length === 0 ? <p className="px-4 py-6 text-sm text-slate-600">No one to show.</p> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[64rem] text-sm tabular-nums print:min-w-0 print:text-xs">
            <thead className="text-left text-xs text-slate-600">
              <tr>
                <th className="px-4 py-2 font-semibold">Employee</th>
                {r.sees.attendance && head(['Present', 'Leave', 'Absent', 'Worked per day'])}
                {laptops && <>{head(['Active per day', 'Idle per day'])}<th className={TH}>Productive</th>{head(['Locks'])}</>}
                {r.sees.work && head(['Calls', 'Emails', 'Tasks done', 'Leads closed'])}
              </tr>
            </thead>
            <tbody className="divide-y">
              {people.map((p) => (
                <tr key={p.user_id} className="break-inside-avoid">
                  <td className="px-4 py-2"><Link className="font-semibold underline-offset-2 hover:underline" href={`/admin/monitoring?tab=person&person=${p.user_id}`}>{p.name}</Link><p className="text-xs text-slate-600">{p.department || '-'}</p></td>
                  {r.sees.attendance && <><td className={NUM}>{p.attendance?.present ?? '-'}</td><td className={NUM}>{p.attendance?.leave ?? '-'}</td><td className={NUM}>{p.attendance?.absent ?? '-'}</td><td className={NUM}>{min(p.attendance && perDay(p.attendance.worked_min, p.attendance.present))}</td></>}
                  {laptops && <><td className={NUM}>{min(p.laptop?.active_min)}</td><td className={NUM}>{min(p.laptop?.idle_min)}</td><td className="px-2 py-2"><Productive pct={p.laptop?.productive_pct ?? null} /></td><td className={NUM}>{p.laptop?.locks ?? '-'}</td></>}
                  {r.sees.work && <><td className={NUM}>{p.work?.calls ?? '-'}</td><td className={NUM}>{p.work?.emails ?? '-'}</td><td className={NUM}>{p.work?.tasks_done ?? '-'}</td><td className={NUM}>{p.work?.leads_closed ?? '-'}</td></>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
