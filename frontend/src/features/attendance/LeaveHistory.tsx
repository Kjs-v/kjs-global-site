'use client';
// Every change of one person's leave balance, newest first (mine, or HR looking at someone).
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { Button, fmtDay } from '@/shared/ui/ui';
import type { LedgerRow } from './api';
import { kindName } from './leave';

type Page = { page: number; pages: number; rows: LedgerRow[] };

export default function LeaveHistory({ path }: { path: string }) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const load = useCallback(() => {
    api<Page>(`${path}?page=${page}`).then((d) => { setData(d); setErr(null); }).catch(setErr);
  }, [path, page]);
  useEffect(() => { load(); }, [load]);
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!data) return <Loading />;
  if (!data.rows.length) return <p className="card p-4 text-sm text-slate-500">Nothing yet.</p>;
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-slate-500">
          <tr><th className="p-2">For</th><th className="p-2">Type</th><th className="p-2">What</th><th className="p-2 text-right">Days</th><th className="p-2">Note</th></tr>
        </thead>
        <tbody className="divide-y">
          {data.rows.map((r) => (
            <tr key={r.id}>
              <td className="whitespace-nowrap p-2">{fmtDay(r.effective_on, true)}</td>
              <td className="p-2">{r.type}</td>
              <td className="p-2">{kindName(r.kind)}{r.by && <span className="text-slate-500"> ({r.by})</span>}</td>
              <td className={`p-2 text-right font-semibold ${r.days < 0 ? 'text-red-700' : 'text-emerald-700'}`}>{r.days > 0 ? `+${r.days}` : r.days}</td>
              <td className="p-2 text-slate-500">{r.reason}{r.expires_on && ` until ${fmtDay(r.expires_on, true)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {data.pages > 1 && (
        <div className="flex items-center justify-end gap-2 p-2 text-xs">
          <Button size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Newer</Button>
          <span>{page} of {data.pages}</span>
          <Button size="sm" disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Older</Button>
        </div>
      )}
    </div>
  );
}
