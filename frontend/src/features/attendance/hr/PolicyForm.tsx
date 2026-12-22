'use client';
// A new policy version of a leave type. It starts from the last one's values, except how many days: nothing is guessed.
import { useState } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { Button } from '@/shared/ui/ui';
import { EVERY, MONTHS, policyBody, type Policy } from './api';

export default function PolicyForm({ typeId, last, onSaved, onCancel }: { typeId: number; last?: Policy; onSaved: () => void; onCancel: () => void }) {
  const toast = useToast();
  const [every, setEvery] = useState<string>(last?.credit_every ?? '');
  const [unused, setUnused] = useState<string>(last?.unused ?? '');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  async function send(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = policyBody(new FormData(e.currentTarget));
    if (every === 'custom' && !body.credit_months.length) return setErr('Pick at least one month.');
    setBusy(true);
    setErr('');
    try {
      await api(`/leave/types/${typeId}/policies`, { method: 'POST', body });
      toast('Policy saved');
      onSaved();
    } catch (x) {
      setErr(errorText(x, 'Could not save.'));
      setBusy(false);
    }
  }
  return (
    <form onSubmit={send} className="space-y-3 rounded-lg border border-slate-200 p-3">
      <div className="flex flex-wrap items-end gap-3">
        <label><span className="label">Starts on</span><input name="effective_from" type="date" required className="input" /></label>
        <label><span className="label">Days a year</span><input name="entitlement" type="number" min="0" max="999" step="0.01" required className="input w-24" /></label>
        <label><span className="label">Leave year starts in</span>
          <select name="cycle_start_month" required defaultValue={last?.cycle_start_month ?? ''} className="input"><option value="">Pick…</option>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select>
        </label>
        <label><span className="label">Days are given</span>
          <select name="credit_every" required value={every} onChange={(e) => setEvery(e.target.value)} className="input"><option value="">Pick…</option>{Object.entries(EVERY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        </label>
        <label><span className="label">When</span>
          <select name="timing" required defaultValue={last?.timing ?? ''} className="input"><option value="">Pick…</option><option value="upfront">At the start of the period</option><option value="accrued">At its end</option></select>
        </label>
      </div>
      {every === 'custom' && (
        <fieldset><legend className="label">Months</legend>
          <div className="flex flex-wrap gap-3">{MONTHS.map((m, i) => <label key={m} className="flex items-center gap-1.5"><input type="checkbox" name="credit_months" value={i + 1} defaultChecked={last?.credit_months.includes(i + 1)} /> {m}</label>)}</div>
        </fieldset>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <label><span className="label">Unused days at the end of the year</span>
          <select name="unused" required value={unused} onChange={(e) => setUnused(e.target.value)} className="input"><option value="">Pick…</option><option value="carry">Carried on</option><option value="expire">End</option><option value="encash">Encashed</option></select>
        </label>
        {unused === 'carry' && <label><span className="label">At most (empty = no limit)</span><input name="carry_limit" type="number" min="0" step="0.01" defaultValue={last?.carry_limit ?? ''} className="input w-28" /></label>}
        {unused === 'carry' && <label><span className="label">For how many months (empty = no end)</span><input name="carry_expires_months" type="number" min="1" max="60" defaultValue={last?.carry_expires_months ?? ''} className="input w-28" /></label>}
      </div>
      <div className="flex flex-wrap gap-4">
        <label className="flex items-center gap-1.5"><input type="checkbox" name="prorate" defaultChecked={last?.prorate ?? true} /> Someone who joins midway gets a share</label>
        <label className="flex items-center gap-1.5"><input type="checkbox" name="allow_advance" defaultChecked={last?.allow_advance ?? false} /> HR may give an advance</label>
      </div>
      {err && <p role="alert" className="text-red-700">{err}</p>}
      <div className="flex gap-2"><Button type="submit" variant="primary" disabled={busy}>Save policy</Button><Button onClick={onCancel}>Cancel</Button></div>
    </form>
  );
}
