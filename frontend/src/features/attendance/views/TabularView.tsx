'use client';
// Tabular view: the week as a table with shift, times, hours and status (moved from the page as is).
import { fmtDay, Pill } from '@/shared/ui/ui';
import type { Today, Week } from '../api';
import { format12h, formatHoursHM } from '../time';

export default function TabularView({ weekData, todayData }: { weekData: Week; todayData: Today | null }) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs uppercase text-slate-600 border-b">
          <tr>
            <th className="p-3">Date</th>
            <th className="p-3">Day</th>
            <th className="p-3">Shift</th>
            <th className="p-3">Check-in</th>
            <th className="p-3">Check-out</th>
            <th className="p-3">Total Hours</th>
            <th className="p-3">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {weekData.days.map((d) => (
            <tr key={d.day} className="hover:bg-slate-50/50">
              <td className="p-3 font-mono text-xs">{d.day}</td>
              <td className="p-3 font-medium">{fmtDay(d.day)}</td>
              <td className="p-3 text-xs text-slate-500">{todayData?.shift_name || 'General'}</td>
              <td className="p-3 font-mono text-xs">{d.check_in ? format12h(d.check_in) : '—'}</td>
              <td className="p-3 font-mono text-xs">{d.check_out ? format12h(d.check_out) : '—'}</td>
              <td className="p-3 font-mono font-semibold text-xs">
                {d.hours > 0 ? `${formatHoursHM(d.hours)} Hrs` : '—'}
                {d.break_minutes ? <span className="block text-[10px] font-normal text-slate-500">Break {d.break_minutes} min</span> : null}
              </td>
              <td className="p-3"><Pill value={d.state} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
