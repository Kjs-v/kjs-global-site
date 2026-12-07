'use client';
// Lead Management > Koko Lead: leads that came from a chat with Koko, our website assistant.
import PageTabs from '@/shells/portal/PageTabs';
import { LEAD_TABS } from '@/shells/portal/nav';
import LeadSourceList, { useSourceLeads } from '@/features/leads/LeadSourceList';
import { PageTitle } from '@/shared/ui/ui';

export default function KokoLeadsPage() {
  const { rows, reload, error, more, loadMore } = useSourceLeads('koko');
  return (
    <div className="space-y-5">
      <PageTabs tabs={LEAD_TABS} label="Lead lists" />
      <PageTitle title="Koko chat leads" sub="Visitors who left their details while chatting with Koko. Open one to read the chat summary." />
      <LeadSourceList rows={rows} error={error} onRetry={reload} onMore={more ? loadMore : undefined} empty={{ title: 'No Koko leads yet', text: 'They appear here when a visitor shares their details in the Koko chat.' }} />
    </div>
  );
}
