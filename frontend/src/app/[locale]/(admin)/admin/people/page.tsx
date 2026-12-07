'use client';
// Employees › Team (/admin/people): everyone in the hierarchy, the trees, who is away today, birthdays and (for
// people.manage) the Manage tab. One of the Employees tabs (People · Team · Monitoring); the attendance page's
// "Employees" button opens it too, with a × back. Needs people.view or people.manage and the people area on.
import PeopleView from '@/features/people/PeopleView';
import PageTabs from '@/shells/portal/PageTabs';
import { EMPLOYEE_TABS } from '@/shells/portal/nav';
import { useMe } from '@/shared/lib/me';
import { canSee } from '@/shared/lib/modules';
import { EmptyState } from '@/shared/ui/ui';

export default function TeamPage() {
  const me = useMe();
  return (
    <div className="space-y-5">
      <PageTabs tabs={EMPLOYEE_TABS} label="Employees" />
      {canSee(me, 'people') ? <PeopleView /> : <EmptyState title="Employees › Team is not switched on yet" />}
    </div>
  );
}
