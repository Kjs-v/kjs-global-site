'use client';
// HR's leave page: a tab per job, each only for whoever may do it.
import { useState } from 'react';
import { useMe } from '@/shared/lib/me';
import { Tabs } from '@/shared/ui/ui';
import LeaveApprovals from '../LeaveApprovals';
import LeaveBalancesTab from './LeaveBalancesTab';
import LeaveCalendar from './LeaveCalendar';
import LeaveReport from './LeaveReport';
import LeaveRuns from './LeaveRuns';
import LeaveTypes from './LeaveTypes';

const TABS = [
  { key: 'waiting', label: 'Waiting', perm: 'leave.approve_hr', show: () => <LeaveApprovals /> },
  { key: 'balances', label: 'Balances', perm: null, show: () => <LeaveBalancesTab /> },
  { key: 'calendar', label: 'Calendar', perm: null, show: () => <LeaveCalendar /> },
  { key: 'report', label: 'Report', perm: null, show: () => <LeaveReport /> },
  { key: 'types', label: 'Types and policies', perm: 'leave.manage', show: () => <LeaveTypes /> },
  { key: 'runs', label: 'Giving days', perm: null, show: () => <LeaveRuns /> },
];

export default function LeaveHome() {
  const me = useMe();
  const mine = TABS.filter((t) => t.perm === null || me.permissions.includes(t.perm));
  const [tab, setTab] = useState(mine[0].key);
  return (
    <div className="space-y-5">
      <Tabs items={mine.map(({ key, label }) => ({ key, label }))} value={tab} onChange={setTab} label="Leave" />
      {mine.find((t) => t.key === tab)?.show()}
    </div>
  );
}
