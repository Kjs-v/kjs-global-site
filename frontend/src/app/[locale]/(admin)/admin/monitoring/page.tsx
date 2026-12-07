'use client';
// Employee Monitoring, one page with a tab per screen (features/monitoring). The tab and the person are in
// the address (?tab=person&person=12&date=...), so Back, a reload and a shared link work. A bell opens Team today with
// ?employee=12. Admins see everyone; others the people who report to them.
import PageTabs from '@/shells/portal/PageTabs';
import { EMPLOYEE_TABS } from '@/shells/portal/nav';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import Laptops from '@/features/monitoring/Laptops';
import OneEmployee from '@/features/monitoring/OneEmployee';
import Reports from '@/features/monitoring/Reports';
import TeamToday from '@/features/monitoring/TeamToday';
import { useMe } from '@/shared/lib/me';
import { EmptyState, PageTitle } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import { canSee } from '@/shared/lib/modules';
import { fullAccess } from '@/shared/lib/can';

// useSearchParams needs a Suspense boundary
export default function MonitoringPage() {
  return <Suspense fallback={<Loading />}><Monitoring /></Suspense>;
}

function Monitoring() {
  const me = useMe();
  const at = useSearchParams();
  const on = canSee(me, 'monitoring');
  const mayView = on && me.permissions.includes('monitoring.view');
  const mayApprove = on && me.permissions.includes('monitoring.approve');
  if (!on) return <EmptyState title="Employee Monitoring is not switched on yet" />;

  const tabs = [
    { key: 'team', label: 'Team today', show: true },
    { key: 'person', label: 'One employee', show: mayView },
    { key: 'reports', label: 'Reports', show: mayView },
    { key: 'laptops', label: 'Laptops and alerts', show: mayView },
  ].filter((t) => t.show);
  const tab = tabs.find((t) => t.key === at.get('tab'))?.key ?? 'team';
  return (
    <div className="space-y-5">
      <PageTabs tabs={EMPLOYEE_TABS} label="Employees" />
      <PageTitle title="Employee Monitoring" sub={`${fullAccess(me) ? 'Everyone' : 'The people who report to you'}. Updates the moment something changes.`} />
      {tabs.length > 1 && (
        // Pills, not underlines: under the Employees tabs (People · Team · Monitoring), one level must not look like the other
        <nav aria-label="Employee Monitoring" className="flex flex-wrap gap-1.5 print:hidden">
          {tabs.map((t) => (
            <Link key={t.key} href={t.key === 'team' ? '/admin/monitoring' : `/admin/monitoring?tab=${t.key}`} aria-current={tab === t.key ? 'page' : undefined}
              className={`rounded-full px-3 py-1.5 text-sm font-semibold ${tab === t.key ? 'bg-ink text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:text-slate-900'}`}>{t.label}</Link>
          ))}
        </nav>
      )}
      {tab === 'team' && <TeamToday mayView={mayView} mayApprove={mayApprove} who={at.get('employee')} />}
      {tab === 'laptops' && <Laptops mayApprove={mayApprove} />}
      {tab === 'reports' && <Reports />}
      {tab === 'person' && <OneEmployee id={at.get('person')} date={at.get('date')} />}
    </div>
  );
}
