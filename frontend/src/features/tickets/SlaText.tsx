// One SLA cell ("Due in 3h 40m", "Met on time", "Late by 18h", "No reply") with its due time under it. Used by the
// list's columns and the panel's SLA line, so both always say the same (ticketSla in tickets.ts decides).
import { fmtIST } from '@/shared/ui/ui';
import type { SlaCell } from './tickets';

const TONE = { met: 'text-emerald-700', breached: 'text-red-700', due: 'text-amber-700', none: 'text-slate-500' } as const;

export default function SlaText({ cell }: { cell: SlaCell | null }) {
  if (!cell) return <span className="text-slate-400">—</span>;
  return (
    <>
      <div className={`font-semibold ${TONE[cell.state]}`}>{cell.text}</div>
      <div className="mt-0.5 text-xs text-slate-500">{fmtIST(cell.due)}</div>
    </>
  );
}
