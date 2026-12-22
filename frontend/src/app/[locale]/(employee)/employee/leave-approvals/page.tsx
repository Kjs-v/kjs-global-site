'use client';
// Leave to approve (/employee/leave-approvals): a manager's way in, with no permission needed, and where every leave
// bell and KJS Bot message opens. Not in the menu: Today shows a button when something waits.
import LeaveApprovals from '@/features/attendance/LeaveApprovals';
import { PageTitle } from '@/shared/ui/ui';

export default function LeaveApprovalsPage() {
  return (
    <div className="space-y-6">
      <PageTitle title="Leave to approve" sub="Each request needs two approvals: the employee's manager, then HR." />
      <LeaveApprovals />
    </div>
  );
}
