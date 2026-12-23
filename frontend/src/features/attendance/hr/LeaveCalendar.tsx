'use client';
// Who is away, a month at a time: a row per person, a box per day. Approved and still waiting; never a reason.
import { useMemo, useState } from 'react';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { addDays, Button, EmptyState, todayIST } from '@/shared/ui/ui';
import { shiftMonth, type YearMonth } from '../time';
import { typesOf, type Away, type People } from './api';
import { MONTHS } from './policy';
import { useLoad } from './useLoad';

export default function LeaveCalendar() {
  const [ym, setYm] = useState<YearMonth>(() => { const [y, m] = todayIST().split('-').map(Number); return { year: y, month: m }; });
  const [dept, setDept] = useState('');
  const [type, setType] = useState('');
  const start = `${ym.year}-${String(ym.month).padStart(2, '0')}-01`;
  const n = new Date(Date.UTC(ym.year, ym.month, 0)).getUTCDate();
  const days = Array.from({ length: n }, (_, i) => addDays(start, i));
  const { data: people } = useLoad<People>('/leave/people');
  const { data, err, load } = useLoad<Away[]>(`/leave/calendar?${new URLSearchParams({ start, end: days[n - 1], department: dept, leave_type: type })}`);
  const rows = useMemo(() => { // by person, not by name: two people may share one
    const out = new Map<number, Away[]>();
    for (const a of data ?? []) out.set(a.user_id, [...(out.get(a.user_id) ?? []), a]);
    return [...out.entries()];
  }, [data]);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex items-center gap-2">
          <Button size="sm" aria-label="Previous month" onClick={() => setYm((c) => shiftMonth(c, -1))}>‹</Button>
          <span className="min-w-[9rem] text-center text-sm font-semibold">{MONTHS[ym.month - 1]} {ym.year}</span>
          <Button size="sm" aria-label="Next month" onClick={() => setYm((c) => shiftMonth(c, 1))}>›</Button>
        </div>
        <label><span className="label">Department</span>
          <select className="input" value={dept} onChange={(e) => setDept(e.target.value)}><option value="">Everyone</option>{people?.departments.map((d) => <option key={d}>{d}</option>)}</select>
        </label>
        <label><span className="label">Type</span>
          <select className="input" value={type} onChange={(e) => setType(e.target.value)}><option value="">All</option>{typesOf(people?.people ?? []).map((t) => <option key={t.code} value={t.code}>{t.name}</option>)}</select>
        </label>
        <p className="text-xs text-slate-500"><Box status="approved" /> approved <Box status="pending" /> waiting</p>
      </div>
      {err ? <LoadError error={err} onRetry={load} /> : !data ? <Loading /> : !rows.length ? <EmptyState tone="done" title="Nobody is away" /> : (
        <div className="card overflow-x-auto">
          <table className="text-xs">
            <thead><tr><th className="sticky left-0 bg-white p-2 text-left">Name</th>{days.map((d) => <th key={d} className={`p-1 font-normal ${sunday(d) ? 'text-red-600' : 'text-slate-500'}`}>{Number(d.slice(8))}</th>)}</tr></thead>
            <tbody>
              {rows.map(([id, list]) => (
                <tr key={id} className="border-t">
                  <th scope="row" className="sticky left-0 whitespace-nowrap bg-white p-2 text-left font-semibold">{list[0].name}</th>
                  {days.map((d) => {
                    const a = sunday(d) ? undefined : list.find((x) => x.start_date <= d && d <= x.end_date);
                    return <td key={d} className="p-0.5 text-center">{a && <Box status={a.status} half={a.is_half_day} title={`${a.name}: ${a.type}${a.is_half_day ? ', half day' : ''}, ${a.status === 'approved' ? 'approved' : 'waiting'}`} />}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const sunday = (iso: string) => new Date(`${iso}T00:00:00Z`).getUTCDay() === 0;

function Box({ status, half, title }: { status: string; half?: boolean; title?: string }) {
  return (
    <span title={title} className={`inline-block h-4 rounded-sm align-middle ${half ? 'w-2' : 'w-4'} ${status === 'approved' ? 'bg-sky-500' : 'border border-dashed border-amber-500 bg-amber-100'}`}>
      {title && <span className="sr-only">{title}</span>}
    </span>
  );
}
