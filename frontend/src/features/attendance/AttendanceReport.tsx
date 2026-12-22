'use client';
// Team attendance > View report: a range of days on screen first (each day, or each person's totals). The Excel has the
// same rows and filters; its button shows only with attendance.download (the server checks it too).
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, SAVE_TIMEOUT_MS } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { EmptyState, fmtDay, PageTitle, Pill, Segmented, todayIST } from '@/shared/ui/ui';
import { type TeamReport } from './api';

const STATUS = [['', 'All statuses'], ['present', 'Present only'], ['leave', 'Full-day leaves only'], ['half_day', 'Half days only'], ['absent', 'Absents only']];
const TH = 'whitespace-nowrap p-3';

export default function AttendanceReport({ onClose }: { onClose: () => void }) {
  const toast = useToast();
  const mayDownload = useMe().permissions.includes('attendance.download');
  const [f, setF] = useState(() => ({ start: `${todayIST().slice(0, 7)}-01`, end: todayIST(), user: '', status: '' }));
  const [page, setPage] = useState(1);
  const [view, setView] = useState<'detail' | 'summary'>('detail');
  const [r, setR] = useState<TeamReport | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [people, setPeople] = useState<{ user_id: number; name: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const asked = useRef(0); // only the newest answer may show (a slower older one must not)

  const query = new URLSearchParams({ start_date: f.start, end_date: f.end, ...(f.user && { user_id: f.user }), ...(f.status && { status: f.status }) }).toString();
  const load = useCallback(() => {
    const n = ++asked.current;
    setErr(null);
    setR(null);
    api<TeamReport>(`/attendance/report?${query}&page=${page}`)
      .then((x) => { if (n === asked.current) setR(x); })
      .catch((e) => { if (n === asked.current) setErr(e); });
  }, [query, page]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    api<{ user_id: number; name: string }[]>(`/attendance/team?day=${todayIST()}`).then(setPeople).catch(() => {}); // the report still works for everyone
  }, []);
  const change = (x: Partial<typeof f>) => { setF({ ...f, ...x }); setPage(1); };

  async function download() {
    setBusy(true);
    try {
      const res = await fetch(`/api/v1/attendance/export?${query}`, { headers: { 'x-requested-with': 'kjs' }, signal: AbortSignal.timeout(SAVE_TIMEOUT_MS) });
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.message ?? 'Could not make the file. Try again.');
      const url = URL.createObjectURL(await res.blob());
      const a = Object.assign(document.createElement('a'), { href: url, download: `KJS_Attendance_${f.start}_${f.end}.xlsx` });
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

  const date = (key: 'start' | 'end', label: string) => (
    <label className="text-sm"><span className="label">{label}</span>
      <input type="date" className="input w-40" value={f[key]} onChange={(e) => e.target.value && change({ [key]: e.target.value })} />
    </label>
  );
  return (
    <>
      <PageTitle title="Attendance report" sub={`${fmtDay(f.start, true)} to ${fmtDay(f.end, true)}`}>
        <div className="flex gap-2">
          <button type="button" onClick={onClose} className="btn-ghost py-1.5 text-sm">Back to the day</button>
          {mayDownload && <button type="button" onClick={download} disabled={busy || !r} className="btn-dark py-1.5 text-sm">{busy ? 'Making the file…' : 'Download Excel'}</button>}
        </div>
      </PageTitle>

      <div className="flex flex-wrap items-end gap-3">
        {date('start', 'From')}
        {date('end', 'To')}
        <label className="text-sm"><span className="label">Employee</span>
          <select className="input w-auto" value={f.user} onChange={(e) => change({ user: e.target.value })}>
            <option value="">All employees</option>
            {people.map((p) => <option key={p.user_id} value={p.user_id}>{p.name}</option>)}
          </select>
        </label>
        <label className="text-sm"><span className="label">Status</span>
          <select className="input w-auto" value={f.status} onChange={(e) => change({ status: e.target.value })}>
            {STATUS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <Segmented label="Show" value={view} onChange={setView} options={[{ key: 'detail', label: 'Detailed' }, { key: 'summary', label: 'Summary' }]} />
      </div>
      {f.status && <p className="text-sm text-slate-500">The totals in Summary count only the days with this status.</p>}

      {err != null ? <LoadError error={err} onRetry={load} /> : !r ? <Loading /> : view === 'summary' ? (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
              <tr>{['Name', 'Present', 'Leave', 'Absent', 'Total hours', 'Hours a day'].map((h) => <th key={h} className={TH}>{h}</th>)}</tr>
            </thead>
            <tbody>
              {r.summary.map((s) => (
                <tr key={s.user_id} className="border-t">
                  <td className="p-3 font-medium">{s.name}</td><td className="p-3">{s.present}</td><td className="p-3">{s.leave}</td>
                  <td className="p-3">{s.absent}</td><td className="p-3">{s.total_hours}</td><td className="p-3">{s.avg_hours}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : r.total === 0 ? <EmptyState title="No days match" text="Change the dates, the employee or the status." /> : (
        <>
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
                <tr>{['Name', 'Date', 'Shift', 'In', 'Out', 'Hours', 'Status', 'Source', 'Break (min)'].map((h) => <th key={h} className={TH}>{h}</th>)}</tr>
              </thead>
              <tbody>
                {r.detail.map((d) => (
                  <tr key={`${d.user_id} ${d.day}`} className="border-t">
                    <td className="p-3 font-medium">{d.name}</td><td className="whitespace-nowrap p-3">{fmtDay(d.day, true)}</td><td className="p-3">{d.shift}</td>
                    <td className="p-3">{d.check_in ?? '—'}</td><td className="p-3">{d.check_out ?? '—'}</td><td className="p-3">{d.hours > 0 ? d.hours : '—'}</td>
                    <td className="p-3"><Pill value={d.state} /></td><td className="p-3 capitalize">{d.source ?? '—'}</td><td className="p-3">{d.break_minutes || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between text-sm text-slate-500">
            <span>{r.total} rows</span>
            {r.pages > 1 && (
              <span className="flex items-center gap-2">
                <button type="button" className="btn-ghost py-1" disabled={r.page <= 1} onClick={() => setPage(r.page - 1)}>Previous</button>
                Page {r.page} of {r.pages}
                <button type="button" className="btn-ghost py-1" disabled={r.page >= r.pages} onClick={() => setPage(r.page + 1)}>Next</button>
              </span>
            )}
          </div>
        </>
      )}
    </>
  );
}
