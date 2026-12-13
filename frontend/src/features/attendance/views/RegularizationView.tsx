'use client';
// Regularization: my missed-punch requests with their status (moved from the page as is).
import { fmtDay, Pill } from '@/shared/ui/ui';
import type { Regularization } from '../api';

export default function RegularizationView({ regs, onNewRequest }: { regs: Regularization[]; onNewRequest: () => void }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-base font-bold text-slate-900">Missed Punch Regularization</h3>
          <p className="text-xs text-slate-500">Submit requests to fix forgotten check-in or check-out times.</p>
        </div>
        <button onClick={() => onNewRequest()} className="btn-dark py-1.5 text-xs font-semibold">
          + New Request
        </button>
      </div>

      <div className="card divide-y">
        {regs.length === 0 && <p className="p-4 text-sm text-slate-500">No punch requests submitted.</p>}
        {regs.map((r) => (
          <div key={r.id} className="flex flex-wrap items-center gap-3 p-4 text-sm">
            <div>
              <span className="font-semibold text-slate-800">{fmtDay(r.day)}</span>
              <p className="text-xs font-mono text-slate-500">{r.check_in} to {r.check_out || '—'}</p>
            </div>
            <span className="text-xs text-slate-600 max-w-sm truncate ml-2">“{r.reason}”</span>
            <span className="ml-auto"><Pill value={r.status} /></span>
          </div>
        ))}
      </div>
    </div>
  );
}
