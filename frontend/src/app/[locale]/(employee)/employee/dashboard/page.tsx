'use client';
// E1 "My day" (Today): attendance + availability, task numbers, then leads to work on (deadlines are on tickets).
// My activity (my laptop day) opens right here (?open=activity) with a × back, when monitoring is on for me.
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';
import MyActivity from '@/features/monitoring/MyActivity';
import Panel from '@/shared/ui/ClosablePanel';
import Loading from '@/shared/ui/Loading';
import LeadsTable from '@/features/leads/LeadsTable';
import { useMe } from '@/shared/lib/me';
import TodayCard from '@/features/attendance/TodayCard';
import { api } from '@/shared/lib/api';
import { type TicketPage } from '@/features/tickets/tickets';
import { canSee } from '@/shared/lib/modules';
import { useUpdates } from '@/shared/lib/updates';
import { withFrom } from '@/shared/lib/safe-url';
import { approvalsOnToday } from '@/shells/portal/nav';
import StatTile, { type Tone } from '@/shared/ui/StatTile';
import { buttonClass } from '@/shared/ui/ui';
import type { IconName } from '@/shared/ui/icons';

const HERE = '/employee/dashboard';

// useSearchParams needs a Suspense boundary
export default function EmployeeDashboardPage() {
  return <Suspense fallback={<Loading />}><EmployeeDashboard /></Suspense>;
}

function EmployeeDashboard() {
  const me = useMe();
  const open = useSearchParams().get('open');
  const router = useRouter();
  const activityOn = canSee(me, 'monitoring');
  const updates = useUpdates(me.id);
  // Someone who approves something (sign-ups, missed punches, file deletes) but can't open the admin dashboard has
  // no menu link to All approvals any more: their way in is here (and the notifications)
  const approver = approvalsOnToday(me.permissions);
  const waiting = updates?.approvals ?? 0;
  const leave = updates?.leave_waiting ?? 0; // a manager needs no permission for their people's leave
  const [stats, setStats] = useState<TicketPage['counts'] | null>(null);
  const ticketsOn = canSee(me, 'tickets');
  const behindPanel = open === 'activity';
  useEffect(() => {
    // Tasks became tickets: the counts of Tasks & Track (size 1: only the counts are needed)
    if (!behindPanel && ticketsOn) api<TicketPage>('/tickets?size=1').then((p) => setStats(p.counts)).catch(() => undefined);
  }, [behindPanel, ticketsOn]);
  // Shown whatever monitoring says: when it's off for this person, My activity says so (no silent plain Today)
  if (behindPanel) return <Panel label="My activity" onClose={() => router.replace(HERE)}><MyActivity /></Panel>;

  const hour = Number(new Date().toLocaleString('en-IN', { hour: 'numeric', hour12: false, timeZone: 'Asia/Kolkata' }));
  const greet = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const tiles: { label: string; value: number; icon: IconName; tone: Tone; alert?: boolean }[] = stats ? [
    { label: 'My tickets', value: stats.mine, icon: 'tasks', tone: 'slate' },
    { label: 'Open', value: stats.open, icon: 'clock', tone: 'gold' },
    { label: 'Unassigned', value: stats.unassigned, icon: 'users', tone: 'slate' },
    { label: 'Late', value: stats.breached, icon: 'bell', tone: stats.breached > 0 ? 'red' : 'slate', alert: stats.breached > 0 },
  ] : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-extrabold tracking-tight text-portal-ink md:text-[28px]">{greet}, {me.name.split(' ')[0]}</h1>
          <p className="mt-1 text-[15px] text-portal-muted">Your attendance, tasks and leads for today.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {activityOn && <Link href={`${HERE}?open=activity`} className={buttonClass('outline')}>My activity</Link>}
          {approver && (
            <Link href={withFrom('/admin/approvals', '/employee/dashboard')} className={buttonClass('primary')}>
              Approvals{waiting > 0 ? ` (${waiting})` : ''}
            </Link>
          )}
          {!approver && leave > 0 && (
            <Link href={withFrom('/employee/leave-approvals', HERE)} className={buttonClass('primary')}>Leave to approve ({leave})</Link>
          )}
          {/* Auto Mailing opens inside the portal (separate mail backend, docs/tempS.md "Auto Mailing") */}
          <Link href="/employee/mailing" className={buttonClass('outline')}>Auto Mailing</Link>
        </div>
      </div>
      {canSee(me, 'attendance') && <TodayCard />}
      {stats && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {tiles.map((t) => <StatTile key={t.label} {...t} href="/employee/tasks" />)}
        </div>
      )}
      {me.permissions.includes('leads.view') && (
        <section className="space-y-3">
          <h2 className="text-base font-bold text-portal-ink">My leads</h2>
          <LeadsTable />
        </section>
      )}
    </div>
  );
}
