'use client';
// Shift Schedule: the company's shifts (moved from the page as is).
import type { Shift } from '../api';

export default function ShiftsView({ shifts }: { shifts: Shift[] }) {
  return (
    <div className="space-y-4">
      <h3 className="text-base font-bold text-slate-900">Company Shifts</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        {shifts.map((s) => (
          <div key={s.id} className="card p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold text-slate-800">{s.name} ({s.code})</span>
              {s.is_night_shift && <span className="rounded bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700 font-semibold">Night Shift</span>}
            </div>
            <p className="text-sm font-mono text-slate-600">
              Timings: <b>{s.start_time}</b> to <b>{s.end_time}</b>
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
