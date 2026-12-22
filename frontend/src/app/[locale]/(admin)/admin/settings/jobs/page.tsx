'use client';
// Settings > Background jobs (plan B): switch each job on or off, run one now, see how it last ran, and change the
// settings that tune it. Needs jobs.manage (given person by person; the server refuses anyone else).
// × at the top right goes back to Manage settings, or the start page for someone who can't open it (22 Dec).
import CloseBar from '@/shared/ui/CloseBar';
import { useMe } from '@/shared/lib/me';
import { backTarget, mayOpen } from '@/shells/portal/nav';
import JobsAdmin from '@/features/jobs/JobsAdmin';

export default function JobsPage() {
  const me = useMe();
  return (
    <div className="space-y-6">
      <CloseBar title="Background jobs" sub="What runs by itself: ticket reminders, auto-assign, emails, clean-ups. A value changed here beats the file; a server setting beats both."
        backLabel="Settings" backTo={backTarget('/admin/settings', me.permissions)} canOpen={(p) => mayOpen(p, me.permissions)} />
      <JobsAdmin />
    </div>
  );
}
