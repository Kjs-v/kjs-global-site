'use client';
// All leads: owner, SLA status, reassign. SLA targets come from config/sla.ini.
import PageTabs from '@/shells/portal/PageTabs';
import { LEAD_TABS } from '@/shells/portal/nav';
import { useEffect, useState } from 'react';
import LeadsTable from '@/features/leads/LeadsTable';
import { PageTitle } from '@/shared/ui/ui';
import { api } from '@/shared/lib/api';

type Sla = { respond_minutes: number; resolve_minutes: number; escalate_after_minutes: number; work_hours: string };

export default function AdminLeads() {
  const [sla, setSla] = useState<Sla | null>(null);
  useEffect(() => {
    api<Sla>('/admin/sla').then(setSla).catch(() => undefined); // only the subtitle; the table shows its own error
  }, []);
  return (
    <div className="space-y-6">
      <PageTabs tabs={LEAD_TABS} label="Lead lists" />
      <PageTitle
        title="All Enquiries"
        sub={sla ? `SLA: respond in ${sla.respond_minutes} min, close in ${sla.resolve_minutes} min (working hours ${sla.work_hours} IST). Admins are told ${sla.escalate_after_minutes} min after a miss.` : undefined}
      />
      <LeadsTable admin />
    </div>
  );
}
