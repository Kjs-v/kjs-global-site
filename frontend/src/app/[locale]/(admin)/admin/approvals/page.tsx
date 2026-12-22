// All approvals (/admin/approvals): the inbox lives in the approvals feature, so the dashboard can show it too.
import { ApprovalsInbox } from '@/features/approvals';

export default function Approvals() {
  return <ApprovalsInbox from="/admin/approvals" />;
}
