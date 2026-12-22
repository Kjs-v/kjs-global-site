'use client';
// List view: the week as rows with check-in, the timeline bar, check-out and total hours (moved from the page as is).
// Today's hours and bar tick every second because the page re-renders with its live clock.
import { todayIST } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import type { Week } from '../api';
import { format12h, formatHoursHM } from '../time';
import TimelineBar from '../TimelineBar';

export default function ListView({
  weekData,
  isCheckedIn,
  todayLiveElapsed,
}: {
  weekData: Week | null;
  isCheckedIn: boolean;
  todayLiveElapsed: string | null;
}) {
  return (
    <div className="w-full space-y-1">
      {/* Table Column Headers */}
      <div className="flex items-center justify-between text-[13px] font-semibold text-slate-700 pb-2.5 border-b border-slate-200 px-2">
        <div className="w-20"></div>
        <div className="w-20 text-center">Check-in</div>
        <div className="relative flex-1">
          <div className="absolute left-1/2 -translate-x-1/2 top-0 bottom-0 w-px" />
        </div>
        <div className="w-20 text-center">Check-out</div>
        <div className="w-24 text-right">Total Hours</div>
      </div>

      {/* Rows */}
      {!weekData ? (
        <div className="py-12"><Loading /></div>
      ) : (
        <div className="divide-y divide-slate-100">
          {weekData.days.map((d) => {
            const [y, m, dayNum] = d.day.split('-').map(Number);
            const dt = new Date(Date.UTC(y, m - 1, dayNum));
            const dayName = dt.toLocaleString('en-US', { weekday: 'short', timeZone: 'UTC' });
            const isToday = d.day === todayIST();
            const label = isToday ? `Today,${String(dayNum).padStart(2, '0')}` : `${dayName},${String(dayNum).padStart(2, '0')}`;
            const isSunday = dt.getUTCDay() === 0;

            return (
              <div
                key={d.day}
                className={`flex items-center justify-between py-4 px-2 hover:bg-slate-50/60 transition-colors ${
                  isToday ? 'bg-amber-50/25' : ''
                }`}
              >
                {/* Day label */}
                <div className="w-20 text-[13px] font-medium text-slate-800">
                  <span className={isToday ? 'font-bold text-slate-900' : ''}>{label}</span>
                </div>

                {/* Check-in time */}
                <div className="w-20 text-center text-[13px] font-mono text-slate-600">
                  {d.check_in ? format12h(d.check_in) : '--'}
                </div>

                {/* Start markers (Two gray dots) */}
                <div className="flex items-center gap-1 px-2 text-slate-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-slate-300" />
                  <span className="h-1.5 w-1.5 rounded-full bg-slate-300" />
                </div>

                {/* Middle Timeline Graphic Bar with center line */}
                <div className="relative flex-1 h-7 flex items-center px-1">
                  {/* Center 12:00 PM vertical guide */}
                  <div className="absolute left-1/2 top-0 bottom-0 w-px bg-slate-100" />

                  {isSunday ? (
                    <div className="w-full relative flex items-center justify-center">
                      <div className="w-full h-[1.5px] bg-[#ECC94B]" />
                      <span className="absolute rounded border border-[#ECC94B] bg-white px-2.5 py-0.5 text-[11px] font-medium text-[#B7791F]">
                        Weekend
                      </span>
                    </div>
                  ) : d.state === 'leave' || (d.state === 'half_day' && !d.check_in) ? (
                    <div className="w-full relative flex items-center justify-center">
                      <div className="w-full h-[1.5px] bg-sky-300" />
                      <span className="absolute rounded border border-sky-300 bg-white px-2.5 py-0.5 text-[11px] font-medium text-sky-800">
                        {d.state === 'leave' ? 'Leave' : 'Half day leave'}
                      </span>
                    </div>
                  ) : d.state === 'holiday' ? (
                    <div className="w-full relative flex items-center justify-center">
                      <div className="w-full h-[1.5px] bg-violet-300" />
                      <span className="absolute rounded border border-violet-300 bg-white px-2.5 py-0.5 text-[11px] font-medium text-violet-800">
                        Holiday
                      </span>
                    </div>
                  ) : d.state === 'absent' ? (
                    // A past working day with no check-in (the backend decides; Sundays, holidays and leave never are)
                    <div className="w-full relative flex items-center justify-center">
                      <div className="w-full h-[1.5px] bg-red-500" />
                      <span className="absolute rounded border border-red-600 bg-red-600 px-3 py-0.5 text-[11px] font-bold text-white">
                        Absent
                      </span>
                    </div>
                  ) : d.state === 'not_joined' ? (
                    <div className="w-full relative flex items-center justify-center">
                      <div className="w-full h-[1.5px] bg-slate-200" />
                      <span className="absolute rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-400">
                        Not Joined
                      </span>
                    </div>
                  ) : d.check_in ? (
                    <div className="w-full relative flex items-center">
                      {/* Background subtle line */}
                      <div className="w-full h-[1.5px] bg-slate-200" />
                      {/* Active/Worked timeline segment */}
                      <TimelineBar checkIn={d.check_in} checkOut={d.check_out} isToday={isToday} punches={d.punches} />
                    </div>
                  ) : (
                    <div className="w-full h-[1.5px] bg-slate-100" />
                  )}
                </div>

                {/* End markers (Two gray dots) */}
                <div className="flex items-center gap-1 px-2 text-slate-300">
                  <span className="h-1.5 w-1.5 rounded-full bg-slate-300" />
                  <span className="h-1.5 w-1.5 rounded-full bg-slate-300" />
                </div>

                {/* Check-out time */}
                <div className="w-20 text-center text-[13px] font-mono text-slate-600">
                  {d.check_out ? format12h(d.check_out) : '--'}
                </div>

                {/* Total hours (with live ticking seconds for Today while clocked in!) */}
                <div className="w-24 text-right text-[13px] font-mono font-bold text-slate-900">
                  {isToday && isCheckedIn
                    ? todayLiveElapsed || '00:00:00 Hrs'
                    : d.hours > 0
                    ? `${formatHoursHM(d.hours)} Hrs`
                    : '00:00 Hrs'}
                  {d.break_minutes ? <p className="text-[10px] font-normal text-slate-500">Break {d.break_minutes} min</p> : null}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
