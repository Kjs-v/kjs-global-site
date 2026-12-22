'use client';
// Complete Zoho People Attendance Screen:
// List View (Timeline Graphic Bar), Tabular View, Calendar View, Overtime View, Regularization, Reports, Shifts.
import { useMemo, useState } from 'react';
import { addDays, Msg } from '@/shared/ui/ui';
import { elapsedToday, weekRangeLabel } from '@/features/attendance/time';
import ListView from '@/features/attendance/views/ListView';
import TabularView from '@/features/attendance/views/TabularView';
import CalendarView from '@/features/attendance/views/CalendarView';
import OvertimeView from '@/features/attendance/views/OvertimeView';
import LeavesView from '@/features/attendance/views/LeavesView';
import RegularizationView from '@/features/attendance/views/RegularizationView';
import ReportsView from '@/features/attendance/views/ReportsView';
import ShiftsView from '@/features/attendance/views/ShiftsView';
import LeaveModal from '@/features/attendance/LeaveModal';
import type { LeaveRequest } from '@/features/attendance/api';
import MissedPunchModal from '@/features/attendance/MissedPunchModal';
import { useAttendance } from '@/features/attendance/useAttendance';
import { useLiveClock } from '@/features/attendance/useLiveClock';
import AttendanceTopBar, { type ActiveNav } from '@/features/attendance/AttendanceTopBar';
import PunchStrip from '@/features/attendance/PunchStrip';
import AttendanceBottomBar from '@/features/attendance/AttendanceBottomBar';
import PageTabs from '@/shells/portal/PageTabs';
import { ATTENDANCE_TABS } from '@/shells/portal/nav';
import { useMe } from '@/shared/lib/me';
import LoadError from '@/shared/ui/LoadError';

export default function AttendancePage() {
  const me = useMe();
  const [activeNav, setActiveNav] = useState<ActiveNav>('list');

  // Modals
  const [showLeaveModal, setShowLeaveModal] = useState(false);
  const [showRegModal, setShowRegModal] = useState(false);
  const [changeLeave, setChangeLeave] = useState<LeaveRequest | null>(null); // Change dates of this request

  const liveClock = useLiveClock(); // ticks every second: the punch button, and the List view's live hours and bars

  const {
    todayData, notes, setNotes, weekStart, setWeekStart, setCurMonth, weekData, monthData, leaves, regs, shifts,
    busy, msg, setMsg, loadErr, loadWorkspace, isCheckedIn, isOnLeave, handlePunch, handleBreak, handleMeeting,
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
          onMeeting={handleMeeting}
          setMsg={setMsg}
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
          {activeNav === 'leaves' && <LeavesView leaves={leaves} onApplyLeave={() => setShowLeaveModal(true)} onChange={setChangeLeave} onSaved={loadWorkspace} />}

          {/* VIEW 5: REGULARIZATION */}
          {activeNav === 'regularization' && <RegularizationView regs={regs} onNewRequest={() => setShowRegModal(true)} />}

          {/* VIEW 6: REPORTS */}
          {activeNav === 'reports' && <ReportsView monthData={monthData} />}

          {/* VIEW 7: SHIFT SCHEDULE */}
          {activeNav === 'shifts' && <ShiftsView shifts={shifts} />}
        </div>

        {/* Bottom bar: the four sections (they used to be in the page's own left sidebar) */}
        <AttendanceBottomBar
          me={me}
          activeNav={activeNav}
          setActiveNav={setActiveNav}
          leaves={leaves}
          regs={regs}
          onApplyLeave={() => setShowLeaveModal(true)}
        />
      </main>

      {/* Apply Leave Modal */}
      {showLeaveModal && <LeaveModal setMsg={setMsg} onClose={() => setShowLeaveModal(false)} onSaved={loadWorkspace} />}

      {changeLeave && <LeaveModal key={changeLeave.id} change={changeLeave} setMsg={setMsg} onClose={() => setChangeLeave(null)} onSaved={loadWorkspace} />}

      {/* Missed Punch Modal */}
      {showRegModal && <MissedPunchModal setMsg={setMsg} onClose={() => setShowRegModal(false)} onSaved={loadWorkspace} />}
    </div>
  );
}
