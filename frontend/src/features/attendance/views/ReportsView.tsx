'use client';
// Reports: this month's totals (moved from the page as is).
import type { MonthView } from '../api';

export default function ReportsView({ monthData }: { monthData: MonthView | null }) {
  return (
    <div className="space-y-4">
      <div>
        <h3 className="text-base font-bold text-slate-900">My Attendance Reports</h3>
        <p className="text-xs text-slate-500">Summary metrics and monthly totals.</p>
      </div>

      {monthData && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="card p-4">
            <p className="text-xs text-slate-500 uppercase font-semibold">This Month Working Days</p>
            <p className="text-2xl font-bold mt-1">{monthData.working_days} Days</p>
          </div>
          <div className="card p-4">
            <p className="text-xs text-slate-500 uppercase font-semibold">Present Days</p>
            <p className="text-2xl font-bold text-emerald-700 mt-1">{monthData.summary.present ?? 0} Days</p>
          </div>
          <div className="card p-4">
            <p className="text-xs text-slate-500 uppercase font-semibold">Leaves Taken</p>
            <p className="text-2xl font-bold text-sky-700 mt-1">{monthData.summary.leave ?? 0} Days</p>
          </div>
          <div className="card p-4">
            <p className="text-xs text-slate-500 uppercase font-semibold">Total Logged Time</p>
            <p className="text-2xl font-bold text-slate-800 mt-1">{monthData.total_hours} Hours</p>
          </div>
        </div>
      )}
    </div>
  );
}
