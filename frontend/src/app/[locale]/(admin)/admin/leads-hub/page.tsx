'use client';
// Leads › All leads (plan E): enquiries and imported records in one list; give many at once. Needs leads.assign
// (protected); the download also needs leads.download.
import { PageTitle } from '@/shared/ui/ui';
import PageTabs from '@/shells/portal/PageTabs';
import { LEAD_TABS } from '@/shells/portal/nav';
import LeadsHub from '@/features/leadsHub/LeadsHub';

export default function LeadsHubPage() {
  return (
    <div className="space-y-6">
      <PageTabs tabs={LEAD_TABS} label="Lead lists" />
      <PageTitle title="All leads" sub="Every enquiry and imported record in one list. Give unassigned ones to your team; one ticket each." />
      <LeadsHub />
    </div>
  );
}
