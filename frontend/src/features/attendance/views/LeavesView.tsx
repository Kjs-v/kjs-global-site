'use client';
// Leave Applications: my leave requests with their status (moved from the page as is).
import { Pill } from '@/shared/ui/ui';
import type { LeaveRequest } from '../api';
import { halfLabel } from '../leave';

export default function LeavesView({ leaves, onApplyLeave }: { leaves: LeaveRequest[]; onApplyLeave: () => void }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-base font-bold text-slate-900">My Leave Applications</h3>
          <p className="text-xs text-slate-500">Track whether your submitted leaves are approved, pending, or rejected.</p>
        </div>
        <button onClick={() => onApplyLeave()} className="btn-dark py-1.5 text-xs font-semibold">
          + Apply Leave
        </button>
      </div>

      {/* Status summary */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-slate-500">Total Applied</p>
          <p className="text-xl font-bold text-slate-800">{leaves.length}</p>
        </div>
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-amber-600">Pending Approval</p>
          <p className="text-xl font-bold text-amber-700">{leaves.filter((l) => l.status === 'pending').length}</p>
        </div>
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-emerald-600">Approved</p>
          <p className="text-xl font-bold text-emerald-700">{leaves.filter((l) => l.status === 'approved').length}</p>
        </div>
        <div className="card p-3">
          <p className="text-[11px] font-semibold uppercase text-rose-600">Rejected</p>
          <p className="text-xl font-bold text-rose-700">{leaves.filter((l) => l.status === 'rejected').length}</p>
        </div>
      </div>

      {/* Leave Requests List */}
      <div className="card divide-y">
        {leaves.length === 0 && <p className="p-4 text-sm text-slate-500">No leave applications submitted yet.</p>}
        {leaves.map((l) => (
          <div key={l.id} className="p-4 text-sm hover:bg-slate-50/50 transition-colors">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-slate-900 capitalize">{l.leave_type} Leave</span>
                  <span className="text-xs text-slate-500">
                    ({l.working_days} working {l.working_days === 1 ? 'day' : 'days'})
                    {l.is_half_day && ` · ${halfLabel(l.half_day_session)}`}
                  </span>
                </div>
                <p className="text-xs font-mono text-slate-600">
                  {l.start_date} {l.start_date !== l.end_date ? `to ${l.end_date}` : ''}
                </p>
              </div>

              <div className="flex items-center gap-3">
                <Pill value={l.status} />
              </div>
            </div>

            <div className="mt-2 text-xs text-slate-600">
              <span className="text-slate-400 font-medium">Reason: </span>
              <span>“{l.reason}”</span>
            </div>

            {l.status === 'rejected' && l.rejection_reason && (
              <div className="mt-2 rounded bg-rose-50 border border-rose-200 p-2 text-xs text-rose-700">
                <span className="font-semibold">Admin Rejection Note: </span>
                <span>{l.rejection_reason}</span>
              </div>
            )}

            {l.status === 'approved' && (
              <div className="mt-1 text-[11px] text-emerald-700 font-medium">
                ✓ Approved by Admin
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
