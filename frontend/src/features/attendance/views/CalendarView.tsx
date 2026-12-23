'use client';
// Calendar view: the month's totals and a Monday-first grid of days (moved from the page as is).
import { Pill, todayIST } from '@/shared/ui/ui';
import type { MonthView } from '../api';

export default function CalendarView({ monthData }: { monthData: MonthView }) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-slate-500">Working Days</p>
          <p className="text-xl font-bold">{monthData.working_days}</p>
        </div>
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-emerald-600">Present</p>
          <p className="text-xl font-bold text-emerald-700">{monthData.summary.present ?? 0}</p>
        </div>
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-sky-600">Leaves</p>
          <p className="text-xl font-bold text-sky-700">{monthData.summary.leave ?? 0}</p>
        </div>
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-rose-600">Absent</p>
          <p className="text-xl font-bold text-rose-700">{monthData.summary.absent ?? 0}</p>
        </div>
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-slate-500">Total Hours</p>
          <p className="text-xl font-bold">{monthData.total_hours} h</p>
        </div>
      </div>

      <div className="card overflow-hidden">
        <div className="grid grid-cols-7 border-b border-slate-200 bg-slate-50 text-center text-xs font-bold uppercase text-slate-600">
          {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d, i) => (
            <div key={d} className={`py-2.5 ${i === 6 ? 'text-slate-400 bg-slate-100/50' : ''}`}>{d}</div>
          ))}
        </div>
        <div className="grid grid-cols-7 divide-x divide-y divide-slate-100 bg-slate-200/40">
          {Array.from({ length: monthData.days[0]?.weekday ?? 0 }).map((_, i) => (
            <div key={`empty-${i}`} className="min-h-[5.5rem] bg-slate-50/60 p-2" />
          ))}
          {monthData.days.map((d) => {
            const isSun = d.weekday === 6;
            const isToday = d.day === todayIST();
            return (
              <div
                key={d.day}
                className={`min-h-[5.8rem] p-2 flex flex-col justify-between ${
                  isToday ? 'bg-amber-50/60 ring-2 ring-inset ring-amber-400' : isSun ? 'bg-slate-50/70' : 'bg-white'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className={`text-xs font-bold ${isToday ? 'rounded-full bg-amber-500 px-1.5 py-0.5 text-white' : 'text-slate-700'}`}>
                    {d.day_num}
                  </span>
                  {d.state !== 'upcoming' && d.state !== 'off' && <Pill value={d.state} />}
                  {d.state === 'off' && <span className="text-[10px] text-slate-400">Off</span>}
                </div>
                <div className="text-[11px] my-1">
                  {d.check_in ? (
                    <>
                      <p className="font-mono text-slate-700 font-medium">{d.check_in}–{d.check_out || '…'}</p>
                      {d.hours > 0 && <p className="font-semibold text-emerald-700 font-mono">{d.hours} hrs</p>}
                      {d.break_minutes ? <p className="text-slate-500">Break {d.break_minutes} min</p> : null}
                    </>
                  ) : d.state === 'leave' ? (
                    <span className="text-sky-700 font-medium">Leave</span>
                  ) : d.state === 'half_day' ? (
                    <span className="text-sky-700 font-medium">Half day leave</span>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
