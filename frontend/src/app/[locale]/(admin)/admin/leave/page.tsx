'use client';
// Leave (/admin/leave): HR's side of leave. Each tab needs its own permission (LeaveHome.tsx; the server checks again).
import { PageTitle } from '@/shared/ui/ui';
import LeaveHome from '@/features/attendance/hr/LeaveHome';

export default function LeavePage() {
  return (
    <div className="space-y-6">
      <PageTitle title="Leave" sub="Requests, balances, the leave calendar, and the rules days are given by." />
      <LeaveHome />
    </div>
  );
}
