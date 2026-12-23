'use client';
// My leave balance: a card per type, and the history behind it. Only where the `leave` area is on for me, and only once
// balances have started (before that there is nothing to show).
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/shared/lib/api';
import LoadError from '@/shared/ui/LoadError';
import { Button, fmtDay, todayIST } from '@/shared/ui/ui';
import type { LeaveBalance } from './api';
import LeaveHistory from './LeaveHistory';
import { nDays } from './leave';

export default function LeaveBalances({ refresh }: { refresh: unknown }) {
  const [data, setData] = useState<{ go_live: string | null; balances: LeaveBalance[] } | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [history, setHistory] = useState(false);
  const load = useCallback(() => {
    api<{ go_live: string | null; balances: LeaveBalance[] }>('/leave/balance').then((d) => { setData(d); setErr(null); }).catch(setErr);
  }, []);
  useEffect(() => { load(); }, [load, refresh]);
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!data?.go_live || data.go_live > todayIST()) return null; // HR picked a day ahead: nothing to show until then
  return (
    <section className="space-y-3" aria-label="My leave balance">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-base font-bold text-slate-900">My leave balance</h3>
        <Button size="sm" aria-expanded={history} onClick={() => setHistory(!history)}>{history ? 'Hide history' : 'History'}</Button>
      </div>
      <BalanceCards balances={data.balances} />
      {history && <LeaveHistory path="/leave/ledger" />}
    </section>
  );
}

export function BalanceCards({ balances }: { balances: LeaveBalance[] }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {balances.map((b) => (
        <div key={b.type_id} className="card p-3">
          <p className="text-xs font-semibold text-slate-500">{b.name}</p>
          <p className={`text-xl font-bold ${b.available < 0 ? 'text-red-700' : 'text-slate-800'}`}>{nDays(b.available)}</p>
          <p className="text-xs text-slate-500">{nDays(b.used)} taken{b.pending > 0 && `, ${nDays(b.pending)} waiting`}</p>
          {b.available < 0 && <p className="text-xs text-red-700">An advance: the next days fill it up.</p>}
          {b.next_expiry && <p className="text-xs text-amber-700">{nDays(b.next_expiry.days)} end on {fmtDay(b.next_expiry.on, true)}</p>}
        </div>
      ))}
    </div>
  );
}
