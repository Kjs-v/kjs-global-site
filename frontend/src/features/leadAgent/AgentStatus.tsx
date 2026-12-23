'use client';
// One line above the Leads list while "Lead agent" is picked: how many records the lead platform sent lately, how
// many still wait for auto-assign, and when the last one came. Only for records.lead_agent (the API checks it too).
import { useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import { fmtIST } from '@/shared/ui/ui';
import type { AgentStatus as Status } from './api';

export default function AgentStatus() {
  const [s, setS] = useState<Status | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    api<Status>('/lead-agent/status').then((v) => live && setS(v), () => live && setFailed(true));
    return () => { live = false; };
  }, []);
  if (failed) return <p className="px-1 text-sm text-slate-500">The lead agent&apos;s status could not be loaded.</p>;
  if (!s) return null;
  return (
    <p className="px-1 text-sm text-slate-700" aria-live="polite">
      <b className="text-slate-900">{s.added}</b> {s.added === 1 ? 'record' : 'records'} from the lead agent in the last {s.days} days
      {' · '}<b className="text-slate-900">{s.waiting}</b> waiting to be given out
      {s.last_received_at ? <> · last one {fmtIST(s.last_received_at)}</> : <> · none received yet</>}
    </p>
  );
}
