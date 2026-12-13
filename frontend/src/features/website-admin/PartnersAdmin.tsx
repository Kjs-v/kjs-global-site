'use client';
// Admin > Website > Partners: partner applications from the website, approve or reject.
import { useCallback, useEffect, useState } from 'react';
import { fmtIST, Pill } from '@/shared/ui/ui';
import { api, ApiFailure } from '@/shared/lib/api';
import { partnerLabel } from '@/features/partners/partners';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';

export type Partner = { id: number; name: string; company: string; partner_type: string; country: string; email: string; phone: string; message: string; status: string; created_at: string };

export const countNew = (rows: Partner[]) => rows.filter((p) => p.status === 'new').length;

export default function Partners({ onCount }: { onCount: (n: number) => void }) {
  const [rows, setRows] = useState<Partner[] | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const toast = useToast();
  const load = useCallback(() => {
    setLoadErr(null);
    api<Partner[]>('/content/partners')
      .then((r) => {
        setRows(r);
        onCount(countNew(r));
      })
      .catch(setLoadErr);
  }, [onCount]);
  useEffect(() => {
    load();
  }, [load]);
  async function setStatus(p: Partner, status: string) {
    try {
      await api(`/content/partners/${p.id}/status`, { method: 'POST', body: { status } });
      load();
    } catch (e) {
      toast(e instanceof ApiFailure ? e.message : 'Could not save. Please try again.', 'error');
    }
  }
  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (rows === null) return <Loading />;
  return (
    <div className="space-y-2">
      {rows.length === 0 && <p className="card p-4 text-sm text-slate-500">No partner applications yet.</p>}
      {rows.map((p) => (
        <div key={p.id} className="card space-y-1 p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{p.name}</span>
            <span className="text-slate-500">{p.company && `${p.company} · `}{partnerLabel(p.partner_type)} · {p.country}</span>
            <Pill value={p.status === 'new' ? 'pending' : p.status} label={p.status} />
            <span className="ml-auto text-xs text-slate-400">{fmtIST(p.created_at)} IST</span>
          </div>
          <p><a href={`mailto:${p.email}`} className="underline">{p.email}</a>{p.phone && ` · ${p.phone}`}</p>
          {p.message && <p className="text-slate-600">“{p.message}”</p>}
          {p.status === 'new' && (
            <div className="flex gap-2 pt-1">
              <button onClick={() => setStatus(p, 'approved')} className="btn-dark py-1">Approve</button>
              <button onClick={() => setStatus(p, 'rejected')} className="btn-ghost py-1">Reject</button>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}
