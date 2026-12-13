'use client';
// Team attendance: features/attendance/TeamAttendance.tsx, with the Attendance tabs.
import PageTabs from '@/shells/portal/PageTabs';
import { ATTENDANCE_TABS } from '@/shells/portal/nav';
import TeamAttendance from '@/features/attendance/TeamAttendance';

export default function TeamAttendancePage() {
  return <TeamAttendance tabs={<PageTabs tabs={ATTENDANCE_TABS} label="Attendance" />} />;
}
