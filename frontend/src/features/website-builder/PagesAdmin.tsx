'use client';
// Admin > Website builder > Pages: for each website page, its sections in order. Move a section with ▲ / ▼ (works
// with the keyboard too), switch it on or off, then Save. The website shows the change within about a minute.
import { useCallback, useEffect, useState } from 'react';
import { api, ApiFailure } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { Msg } from '@/shared/ui/ui';
import type { AdminPages } from './api';
import { moveSection, pageLabel, sameRows, saveProblem, sectionLabel, toggleSection, type SectionRow } from './sections';

type Note = { ok: boolean; text: string } | null;
const fail = (e: unknown, fallback: string) => (e instanceof ApiFailure ? e.message : fallback);

export default function PagesAdmin() {
  const [saved, setSaved] = useState<AdminPages | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const load = useCallback(() => {
    setErr(null);
    api<AdminPages>('/admin/site-builder/pages').then(setSaved).catch(setErr);
  }, []);
  useEffect(load, [load]);
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!saved) return <Loading />;
  return (
    <div className="space-y-6">
      <p className="text-xs text-slate-500">
        Only the new website look uses this (site_ui.ini new_look). Saved changes show on the website within about a
        minute once the Website builder area is on for everyone (modules.ini); before that visitors see the default order.
      </p>
      {Object.entries(saved.pages).map(([page, rows]) => (
        // A functional update: two pages saved close together each keep their own result (never the other's old rows)
        <PageCard key={page} page={page} saved={rows} onSaved={(next) => setSaved((s) => s && { pages: { ...s.pages, [page]: next } })} />
      ))}
    </div>
  );
}

function PageCard({ page, saved, onSaved }: { page: string; saved: SectionRow[]; onSaved: (rows: SectionRow[]) => void }) {
  const [rows, setRows] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Note>(null);
  useEffect(() => setRows(saved), [saved]);
  const changed = !sameRows(rows, saved);
  const problem = saveProblem(rows);

  async function save() {
    if (problem || busy) return;
    setBusy(true);
    setMsg(null);
    try {
      const r = await api<{ sections: SectionRow[] }>(`/admin/site-builder/pages/${page}`, { method: 'PUT', body: { sections: rows } });
      onSaved(r.sections);
      setMsg({ ok: true, text: 'Saved.' });
    } catch (e) {
      setMsg({ ok: false, text: fail(e, 'Could not save. Please try again.') });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card p-4" aria-labelledby={`page-${page}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 id={`page-${page}`} className="font-semibold">{pageLabel(page)}</h3>
        {changed && <span className="text-xs font-semibold text-amber-700">Unsaved changes</span>}
      </div>
      <ol className="divide-y rounded-lg ring-1 ring-slate-200">
        {rows.map((r, i) => (
          <li key={r.section} className={`flex flex-wrap items-center gap-3 p-2 text-sm ${r.is_active ? '' : 'bg-slate-50 text-slate-400'}`}>
            <span className="w-6 text-right text-xs text-slate-400">{i + 1}</span>
            <span className="flex-1">{sectionLabel(r.section)}</span>
            <span className="flex gap-1">
              <button type="button" className="btn-ghost px-2 py-1" disabled={busy || i === 0}
                onClick={() => setRows(moveSection(rows, i, -1))} aria-label={`Move ${sectionLabel(r.section)} up`}>▲</button>
              <button type="button" className="btn-ghost px-2 py-1" disabled={busy || i === rows.length - 1}
                onClick={() => setRows(moveSection(rows, i, 1))} aria-label={`Move ${sectionLabel(r.section)} down`}>▼</button>
            </span>
            <label className="flex cursor-pointer items-center gap-2 text-xs">
              <input type="checkbox" checked={r.is_active} disabled={busy} onChange={() => setRows(toggleSection(rows, i))} />
              {r.is_active ? 'On' : 'Off'}
            </label>
          </li>
        ))}
      </ol>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button type="button" className="btn-dark" disabled={!changed || !!problem || busy} onClick={save}>
          {busy ? 'Saving…' : 'Save'}
        </button>
        {changed && <button type="button" className="text-xs underline" disabled={busy} onClick={() => { setRows(saved); setMsg(null); }}>Undo changes</button>}
        {problem && changed && <span className="text-xs text-red-700" role="alert">{problem}</span>}
      </div>
      <div className="mt-2"><Msg msg={msg} /></div>
    </section>
  );
}
