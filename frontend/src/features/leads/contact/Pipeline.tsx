'use client';
import { useOutcomes } from '../outcomes';
import { useState } from 'react';
import { fmtIST } from '@/shared/ui/ui';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { type Lead } from '../api';

const STAGES = [
  { key: 'new', label: 'New', dot: 'bg-sky-500' },
  { key: 'contacted', label: 'Contacted', dot: 'bg-amber-500' },
  { key: 'closed', label: 'Closed', dot: 'bg-emerald-500' },
] as const;

function ago(iso: string) {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 60) return `${mins} minute${mins === 1 ? '' : 's'}`;
  const h = Math.round(mins / 60);
  if (h < 48) return `${h} hour${h === 1 ? '' : 's'}`;
  return `${Math.round(h / 24)} days`;
}

export default function Pipeline({ lead, onChange }: { lead: Lead; onChange: () => void }) {
  const outcomes = useOutcomes(); // the one list, from the server (plan C)
  const [closing, setClosing] = useState(false);
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  async function move(status: string, outcome = '') {
    setBusy(true);
    setErr('');
    try {
      await api(`/employee/leads/${lead.id}`, { method: 'PATCH', body: { status, outcome } });
      setClosing(false);
      onChange();
    } catch (e) {
      setErr(errorText(e, 'Could not change the stage.'));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="card space-y-3 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="font-semibold">Lead Pipeline</h2>
          <p className="text-xs text-slate-500">Track movement across the sales funnel</p>
        </div>
        <div className="flex flex-wrap gap-2 text-xs text-slate-600">
          <span className="rounded-md border border-slate-200 px-2 py-1">Received {fmtIST(lead.created_at)}</span>
          <span className="rounded-md border border-slate-200 px-2 py-1">{ago(lead.created_at)} ago</span>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {STAGES.map((s) => {
          const here = lead.status === s.key;
          return (
            <button key={s.key} type="button" disabled={busy || here}
              onClick={() => (s.key === 'closed' ? setClosing(true) : move(s.key))}
              aria-pressed={here}
              className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm ${here ? 'bg-blue-600 font-semibold text-white' : 'bg-slate-50 text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'}`}>
              <span className={`h-2 w-2 rounded-full ${here ? 'bg-white' : s.dot}`} />{s.label}
            </button>
          );
        })}
        {closing && (
          <select autoFocus disabled={busy} defaultValue="" onChange={(e) => e.target.value && move('closed', e.target.value)} className="input w-auto py-1 text-base md:text-sm">
            <option value="">Close with outcome…</option>
            {outcomes.filter((o) => o.key !== 'call_back').map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
          </select>
        )}
      </div>
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  );
}
