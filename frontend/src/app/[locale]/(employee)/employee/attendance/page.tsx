'use client';
// Complete Zoho People Attendance Screen:
// List View (Timeline Graphic Bar), Tabular View, Calendar View, Overtime View, Regularization, Reports, Shifts.
import { useMemo, useState } from 'react';
import { addDays, fmtDay, Msg, Pill } from '@/shared/ui/ui';
import { elapsedToday, weekRangeLabel } from '@/features/attendance/time';
import ListView from '@/features/attendance/views/ListView';
import TabularView from '@/features/attendance/views/TabularView';
import CalendarView from '@/features/attendance/views/CalendarView';
import OvertimeView from '@/features/attendance/views/OvertimeView';
import LeaveModal from '@/features/attendance/LeaveModal';
import MissedPunchModal from '@/features/attendance/MissedPunchModal';
import { useAttendance } from '@/features/attendance/useAttendance';
import { useLiveClock } from '@/features/attendance/useLiveClock';
import AttendanceTopBar, { type ActiveNav } from '@/features/attendance/AttendanceTopBar';
import PunchStrip from '@/features/attendance/PunchStrip';
import PageTabs from '@/shells/portal/PageTabs';
import { ATTENDANCE_TABS } from '@/shells/portal/nav';
import PeopleWindow from '@/features/people/PeopleWindow';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import LoadError from '@/shared/ui/LoadError';

// The four sections: shown in the bar at the bottom of the page
const SECTIONS: { id: ActiveNav; label: string }[] = [
  { id: 'leaves', label: 'Leave Applications' },
  { id: 'regularization', label: 'Regularization' },
  { id: 'reports', label: 'Reports' },
  { id: 'shifts', label: 'Shift Schedule' },
];

export default function AttendancePage() {
  const me = useMe();
  const [activeNav, setActiveNav] = useState<ActiveNav>('list');

  // Modals
  const [showPeople, setShowPeople] = useState(false); // the Employees window (people.view or people.manage, area people)
  const [showLeaveModal, setShowLeaveModal] = useState(false);
  const [showRegModal, setShowRegModal] = useState(false);

  const liveClock = useLiveClock(); // ticks every second: the punch button, and the List view's live hours and bars

  const {
    todayData, notes, setNotes, weekStart, setWeekStart, setCurMonth, weekData, monthData, leaves, regs, shifts,
    busy, msg, setMsg, loadErr, loadWorkspace, isCheckedIn, isOnLeave, handlePunch, handleBreak,
  } = useAttendance();

  // Week range string: "05-Jan-2026 - 11-Jan-2026"
  const weekRangeStr = useMemo(() => weekRangeLabel(weekStart), [weekStart]);

  function shiftWeek(days: number) {
    setWeekStart((cur) => addDays(cur, days));
  }

  // Live elapsed time for today if checked in: updates every second (e.g. "00:45:20 Hrs")
  const todayLiveElapsed = useMemo(() => elapsedToday(todayData, isCheckedIn), [isCheckedIn, todayData, liveClock]);


  return (
    <div className="flex h-full w-full bg-white select-none overflow-hidden">
      {/* 2. Main Workspace - Edge to Edge */}
      <main className="flex-1 flex flex-col h-full bg-white overflow-hidden">
        {/* Top Bar with Centered Date Range Navigator & View Quick Icons */}
        <AttendanceTopBar
          tabs={<PageTabs tabs={ATTENDANCE_TABS} label="Attendance" compact />}
          activeNav={activeNav}
          setActiveNav={setActiveNav}
          monthData={monthData}
          weekRangeStr={weekRangeStr}
          setCurMonth={setCurMonth}
          shiftWeek={shiftWeek}
        />

        {/* Action Strip (Notes, Shift Badge, Break note, Big Punch Button with Live Clock) */}
        <PunchStrip
          me={me}
          todayData={todayData}
          notes={notes}
          setNotes={setNotes}
          isCheckedIn={isCheckedIn}
          isOnLeave={isOnLeave}
          busy={busy}
          liveClock={liveClock}
          handlePunch={handlePunch}
          handleBreak={handleBreak}
        />

        {loadErr != null && <div className="px-6 pt-2 shrink-0"><LoadError error={loadErr} onRetry={loadWorkspace} /></div>}
        {msg && <div className="px-6 pt-2 shrink-0 empty:hidden"><Msg msg={msg} /></div>}

        {/* 3. Main Views Scrollable Area */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          {/* VIEW 1: LIST VIEW (Pixel faithful to reference image) */}
          {activeNav === 'list' && <ListView weekData={weekData} isCheckedIn={isCheckedIn} todayLiveElapsed={todayLiveElapsed} />}

          {/* VIEW 2: TABULAR VIEW */}
          {activeNav === 'tabular' && weekData && <TabularView weekData={weekData} todayData={todayData} />}

          {/* VIEW 3: CALENDAR VIEW */}
          {activeNav === 'calendar' && monthData && <CalendarView monthData={monthData} />}

          {/* VIEW 4: OVERTIME VIEW */}
          {activeNav === 'overtime' && weekData && <OvertimeView weekData={weekData} />}

          {/* VIEW: LEAVE APPLICATIONS & APPROVAL STATUS */}
          {activeNav === 'leaves' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold text-slate-900">My Leave Applications</h3>
                  <p className="text-xs text-slate-500">Track whether your submitted leaves are approved, pending, or rejected.</p>
                </div>
                <button onClick={() => setShowLeaveModal(true)} className="btn-dark py-1.5 text-xs font-semibold">
                  + Apply Leave
                </button>
              </div>

              {/* Status summary */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="card p-3">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">Total Applied</p>
                  <p className="text-xl font-bold text-slate-800">{leaves.length}</p>
                </div>
                <div className="card p-3">
                  <p className="text-[11px] font-semibold uppercase text-amber-600">Pending Approval</p>
                  <p className="text-xl font-bold text-amber-700">{leaves.filter((l) => l.status === 'pending').length}</p>
                </div>
                <div className="card p-3">
                  <p className="text-[11px] font-semibold uppercase text-emerald-600">Approved</p>
                  <p className="text-xl font-bold text-emerald-700">{leaves.filter((l) => l.status === 'approved').length}</p>
                </div>
                <div className="card p-3">
                  <p className="text-[11px] font-semibold uppercase text-rose-600">Rejected</p>
                  <p className="text-xl font-bold text-rose-700">{leaves.filter((l) => l.status === 'rejected').length}</p>
                </div>
              </div>

              {/* Leave Requests List */}
              <div className="card divide-y">
                {leaves.length === 0 && <p className="p-4 text-sm text-slate-500">No leave applications submitted yet.</p>}
                {leaves.map((l) => (
                  <div key={l.id} className="p-4 text-sm hover:bg-slate-50/50 transition-colors">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-900 capitalize">{l.leave_type} Leave</span>
                          <span className="text-xs text-slate-500">
                            ({l.working_days} working {l.working_days === 1 ? 'day' : 'days'})
                            {l.is_half_day && ` · Half Day (${l.half_day_session || 'first'})`}
                          </span>
                        </div>
                        <p className="text-xs font-mono text-slate-600">
                          {l.start_date} {l.start_date !== l.end_date ? `to ${l.end_date}` : ''}
                        </p>
                      </div>

                      <div className="flex items-center gap-3">
                        <Pill value={l.status} />
                      </div>
                    </div>

                    <div className="mt-2 text-xs text-slate-600">
                      <span className="text-slate-400 font-medium">Reason: </span>
                      <span>“{l.reason}”</span>
                    </div>

                    {l.status === 'rejected' && l.rejection_reason && (
                      <div className="mt-2 rounded bg-rose-50 border border-rose-200 p-2 text-xs text-rose-700">
                        <span className="font-semibold">Admin Rejection Note: </span>
                        <span>{l.rejection_reason}</span>
                      </div>
                    )}

                    {l.status === 'approved' && (
                      <div className="mt-1 text-[11px] text-emerald-700 font-medium">
                        ✓ Approved by Admin
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* VIEW 5: REGULARIZATION */}
          {activeNav === 'regularization' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-base font-bold text-slate-900">Missed Punch Regularization</h3>
                  <p className="text-xs text-slate-500">Submit requests to fix forgotten check-in or check-out times.</p>
                </div>
                <button onClick={() => setShowRegModal(true)} className="btn-dark py-1.5 text-xs font-semibold">
                  + New Request
                </button>
              </div>

              <div className="card divide-y">
                {regs.length === 0 && <p className="p-4 text-sm text-slate-500">No punch requests submitted.</p>}
                {regs.map((r) => (
                  <div key={r.id} className="flex flex-wrap items-center gap-3 p-4 text-sm">
                    <div>
                      <span className="font-semibold text-slate-800">{fmtDay(r.day)}</span>
                      <p className="text-xs font-mono text-slate-500">{r.check_in} to {r.check_out || '—'}</p>
                    </div>
                    <span className="text-xs text-slate-600 max-w-sm truncate ml-2">“{r.reason}”</span>
                    <span className="ml-auto"><Pill value={r.status} /></span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* VIEW 6: REPORTS */}
          {activeNav === 'reports' && (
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
          )}

          {/* VIEW 7: SHIFT SCHEDULE */}
          {activeNav === 'shifts' && (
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
          )}
        </div>

        {/* Bottom bar: the four sections (they used to be in the page's own left sidebar) */}
        <div className="flex items-center gap-1 border-t border-slate-200 bg-white px-6 py-2 shrink-0 overflow-x-auto">
          {SECTIONS.map((m) => {
            const badge = m.id === 'leaves' ? leaves.filter((l) => l.status === 'pending').length
              : m.id === 'regularization' ? regs.filter((r) => r.status === 'pending').length : 0;
            return (
              <button
                key={m.id}
                onClick={() => setActiveNav(m.id)}
                className={`flex items-center gap-1.5 whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                  activeNav === m.id ? 'bg-blue-50 text-[#4E89F8] font-semibold' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <span>{m.label}</span>
                {badge > 0 && <span className="rounded-full bg-amber-500 px-1.5 text-[10px] text-white font-bold">{badge}</span>}
              </button>
            );
          })}
          {canSee(me, 'people') && (me.permissions.includes('people.view') || me.permissions.includes('people.manage')) && (
            // Employees › Team's content, as a window over this page (closing it keeps your section, week or month)
            <button onClick={() => setShowPeople(true)}
              className="flex items-center gap-1.5 whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900">
              Employees
            </button>
          )}
          {showPeople && <PeopleWindow onClose={() => setShowPeople(false)} />}
          <button
            onClick={() => setShowLeaveModal(true)}
            className="ml-auto whitespace-nowrap rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-2xs hover:bg-slate-50 transition-colors"
          >
            + Apply Leave
          </button>
        </div>
      </main>

      {/* Apply Leave Modal */}
      {showLeaveModal && <LeaveModal setMsg={setMsg} onClose={() => setShowLeaveModal(false)} onSaved={loadWorkspace} />}

      {/* Missed Punch Modal */}
      {showRegModal && <MissedPunchModal setMsg={setMsg} onClose={() => setShowRegModal(false)} onSaved={loadWorkspace} />}
    </div>
  );
}
