'use client';
// Overtime view: hours beyond the 9-hour shift, day by day for the week (moved from the page as is).
import { fmtDay } from '@/shared/ui/ui';
import type { Week } from '../api';
import { round2 } from '../time';

export default function OvertimeView({ weekData }: { weekData: Week }) {
  return (
    <div className="space-y-4">
      <div className="rounded-lg bg-slate-50 p-4 border border-slate-200 text-xs text-slate-600">
        <p className="font-semibold text-slate-800">💡 Standard Shift Duration: 9.0 Hours</p>
        <p>Hours worked beyond 9.0 hours on working days are automatically accounted for as Overtime (OT).</p>
      </div>

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-xs uppercase text-slate-600 border-b">
            <tr>
              <th className="p-3">Date</th>
              <th className="p-3">Day</th>
              <th className="p-3">Actual Hours</th>
              <th className="p-3">Standard Shift</th>
              <th className="p-3">Overtime Hours</th>
              <th className="p-3">OT Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {weekData.days.map((d) => {
              const ot = d.hours > 9.0 ? round2(d.hours - 9.0) : 0;
              return (
                <tr key={d.day} className="hover:bg-slate-50/50">
                  <td className="p-3 font-mono text-xs">{d.day}</td>
                  <td className="p-3 font-medium">{fmtDay(d.day)}</td>
                  <td className="p-3 font-mono font-semibold text-xs">{d.hours > 0 ? `${d.hours} h` : '—'}</td>
                  <td className="p-3 font-mono text-xs text-slate-500">9.0 h</td>
                  <td className="p-3 font-mono font-bold text-xs text-emerald-700">{ot > 0 ? `+${ot} h` : '—'}</td>
                  <td className="p-3">
                    {ot > 0 ? (
                      <span className="rounded bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                        Overtime
                      </span>
                    ) : (
                      <span className="text-xs text-slate-400">Regular</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
