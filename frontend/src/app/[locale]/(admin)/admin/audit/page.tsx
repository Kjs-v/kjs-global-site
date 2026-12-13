'use client';
// Activity log: who changed what, and when. Codes and details in plain words (shared/lib/plain-words), never JSON.
import { useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { actionWords, detailWords, words } from '@/shared/lib/plain-words';
import { EmptyState, PageTitle } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';

type Row = { id: number; at: string; actor_label: string; action: string; entity_type: string; entity_id: string | null; after: Record<string, unknown> | null };

export default function AuditPage() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api<Row[]>('/admin/audit?limit=200').then(setRows).catch((e) => setError(errorText(e, 'Could not load.')));
  }, []);

  return (
    <div className="space-y-5">
      <PageTitle title="Activity log" sub="Who changed what, and when. Entries can't be edited or deleted (enforced by the database)." />
      {error && <p role="alert" className="card p-4 text-sm text-red-700">{error}</p>}
      {!error && rows === null && <Loading />}
      {rows?.length === 0 && <EmptyState title="Nothing logged yet" text="Changes made in the portal show here." />}
      {!!rows?.length && (
        <div className="overflow-x-auto rounded-2xl border border-portal-line bg-portal-card shadow-portal">
          <table className="w-full min-w-[640px] text-sm text-portal-text">
            <thead className="border-b border-portal-line bg-[#fafbfc] text-left text-[11px] uppercase tracking-[0.06em] text-portal-muted">
              <tr><th className="px-4 py-3">When (IST)</th><th className="px-4 py-3">Who</th><th className="px-4 py-3">What</th><th className="px-4 py-3">Details</th></tr>
            </thead>
            <tbody className="divide-y divide-portal-line-soft">
              {rows.map((r) => {
                const details = detailWords(r.after);
                return (
                  <tr key={r.id} className="align-top transition-colors hover:bg-[#fafbfd]">
                    <td className="whitespace-nowrap px-4 py-3">{new Date(r.at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' })}</td>
                    <td className="px-4 py-3">{r.actor_label}</td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-portal-ink">{actionWords(r.action)}</p>
                      <p className="text-xs text-portal-muted">{words(r.entity_type, true)}{r.entity_id ? ` #${r.entity_id}` : ''}</p>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {details.length === 0 ? <span className="text-portal-muted">—</span> : (
                        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
                          {details.map((d, i) => (
                            <div key={i} className="contents">
                              <dt className="text-portal-muted">{d.label}</dt>
                              <dd className="min-w-0 break-words">{d.value}</dd>
                            </div>
                          ))}
                        </dl>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
