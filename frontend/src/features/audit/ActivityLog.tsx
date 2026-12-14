'use client';
// Activity log: who changed what, and when, one page at a time (page size: config/audit.ini).
// Codes and details in plain words (shared/lib/plain-words), never JSON.
import { useEffect, useState } from 'react';
import { errorText } from '@/shared/ui/LoadError';
import { actionWords, detailWords, words } from '@/shared/lib/plain-words';
import { EmptyState, PageTitle } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import { loadAuditPage, type AuditPage } from './api';
import { pageNumbers } from './pages';
import Details from './Details';

const when = (at: string) =>
  new Date(at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit' });

export default function ActivityLog() {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AuditPage | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(true); // a page is loading: the old one stays, faded, until the new one comes
  const [tries, setTries] = useState(0); // "Try again" loads the same page once more

  useEffect(() => {
    let live = true; // a quick second click must not show the first page's answer
    loadAuditPage(page)
      .then((d) => {
        if (!live) return;
        const last = Math.max(1, Math.ceil(d.total / d.page_size));
        if (d.rows.length === 0 && page > last) setPage(last); // the log got shorter: step back
        else { setData(d); setBusy(false); }
      })
      .catch((e) => { if (live) { setError(errorText(e, 'Could not load.')); setBusy(false); } });
    return () => { live = false; };
  }, [page, tries]);

  const start = () => { setError(''); setBusy(true); }; // on the click, not in the effect (react-hooks/set-state-in-effect)
  const go = (n: number) => { if (n === page) return; start(); setPage(n); window.scrollTo({ top: 0, behavior: 'smooth' }); };
  const last = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <div className="space-y-5">
      <PageTitle title="Activity log" sub="Who changed what, and when. Entries can't be edited or deleted (enforced by the database)." />
      {error && (
        <div role="alert" className="card flex items-center justify-between gap-3 p-4 text-sm text-red-700">
          <span>{error}</span>
          <button className="btn-ghost" onClick={() => { start(); setTries((n) => n + 1); }}>Try again</button>
        </div>
      )}
      {!error && data === null && <Loading />}
      {!error && data?.total === 0 && <EmptyState title="Nothing logged yet" text="Changes made in the portal show here." />}
      {!error && !!data?.rows.length && (
        <div aria-busy={busy} className={`overflow-x-auto rounded-2xl border border-portal-line bg-portal-card shadow-portal transition-opacity ${busy ? 'opacity-50' : ''}`}>
          <table className="w-full min-w-[640px] text-sm text-portal-text">
            <thead className="border-b border-portal-line bg-[#fafbfc] text-left text-[11px] uppercase tracking-[0.06em] text-portal-muted">
              <tr><th className="px-4 py-3">When (IST)</th><th className="px-4 py-3">Who</th><th className="px-4 py-3">What</th><th className="px-4 py-3">Details</th></tr>
            </thead>
            <tbody className="divide-y divide-portal-line-soft">
              {data.rows.map((r) => (
                <tr key={r.id} className="align-top transition-colors hover:bg-[#fafbfd]">
                  <td className="whitespace-nowrap px-4 py-3">{when(r.at)}</td>
                  <td className="px-4 py-3">{r.actor_label}</td>
                  <td className="px-4 py-3">
                    <p className="font-semibold text-portal-ink">{actionWords(r.action)}</p>
                    <p className="text-xs text-portal-muted">{words(r.entity_type, true)}{r.entity_id ? ` #${r.entity_id}` : ''}</p>
                  </td>
                  <td className="px-4 py-3 text-xs"><Details items={detailWords(r.after)} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!error && data && last > 1 && (
        <nav aria-label="Activity log pages" className="flex flex-wrap items-center justify-center gap-1.5 text-sm">
          <button className="btn-ghost" disabled={busy || page === 1} onClick={() => go(page - 1)}>Previous</button>
          {pageNumbers(page, last).map((n, i) => n === '…'
            ? <span key={`gap-${i}`} className="px-1 text-portal-muted">…</span>
            : <button key={n} disabled={busy} aria-current={n === page ? 'page' : undefined} onClick={() => go(n)}
                className={`min-w-9 rounded-lg px-2.5 py-1.5 font-semibold tabular-nums ${n === page ? 'bg-ink text-white' : 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50'}`}>{n}</button>)}
          <button className="btn-ghost" disabled={busy || page === last} onClick={() => go(page + 1)}>Next</button>
          <span className="ml-2 text-portal-muted tabular-nums">{data.total} entries</span>
        </nav>
      )}
    </div>
  );
}
