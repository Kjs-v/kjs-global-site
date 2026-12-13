'use client';
// Settings > Background jobs (plan B): switch each job on or off, run one now, see how it last ran, and change the
// settings that tune it. Needs jobs.manage (given person by person; the server refuses anyone else).
import Link from 'next/link';
import { PageTitle } from '@/shared/ui/ui';
import JobsAdmin from '@/features/jobs/JobsAdmin';

export default function JobsPage() {
  return (
    <div className="space-y-6">
      <PageTitle title="Background jobs" sub="What runs by itself: ticket reminders, auto-assign, emails, clean-ups. A value changed here beats the file; a server setting beats both.">
        <Link href="/admin/settings" className="btn-ghost">Config files</Link>
      </PageTitle>
      <JobsAdmin />
    </div>
  );
}
