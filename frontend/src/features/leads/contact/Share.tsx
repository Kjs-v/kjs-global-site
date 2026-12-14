'use client';
import { useState } from 'react';
import { useMe } from '@/shared/lib/me';
import LoadError from '@/shared/ui/LoadError';
import { api, ApiFailure, type Colleague } from '@/shared/lib/api';
import { useLoad } from '@/shared/lib/use-load';
import { type Lead } from '../api';

/** Lead Share: hand the lead to a colleague (admins and leads.view_all: assign it to anyone). */
export default function Share({ lead, onDone }: { lead: Lead; onDone: () => void }) {
  const me = useMe();
  const all = me.permissions.includes('leads.view_all');
  const [err, setErr] = useState('');
  const { data: staff, error: loadErr, load: loadStaff } = useLoad<Colleague[]>('/employee/colleagues', []);
  async function give(userId: string) {
    if (!userId) return;
    try {
      await api(all ? `/admin/leads/${lead.id}/assign` : `/employee/leads/${lead.id}/handover`, { method: 'POST', body: { user_id: Number(userId) } });
      onDone();
    } catch (e) {
      setErr(e instanceof ApiFailure ? e.message : 'Could not share the lead.');
    }
  }
  return (
    <div className="mt-3 space-y-2">
      <label className="label" htmlFor="share-to">Share with</label>
      <select id="share-to" defaultValue="" onChange={(e) => give(e.target.value)} className="input">
        <option value="">{loadErr ? 'Could not load the list' : 'Pick a colleague…'}</option>
        {staff.filter((c) => c.id !== lead.assigned_to).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
      {loadErr != null && <LoadError error={loadErr} onRetry={loadStaff} />}
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  );
}
