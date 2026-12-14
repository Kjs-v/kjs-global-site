'use client';
// Admin > Website > Text & SEO: every page text and SEO line, with its default.
import { useCallback, useEffect, useState } from 'react';
import { Msg, Pill } from '@/shared/ui/ui';
import { api, ApiFailure } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';

type TextRow = { key: string; label: string; value: string; changed: boolean };

export default function Texts() {
  const [rows, setRows] = useState<TextRow[] | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const load = useCallback(() => {
    setLoadErr(null);
    api<TextRow[]>('/content/texts').then((r) => setRows(r.filter((x) => !x.key.startsWith('koko.')))).catch(setLoadErr);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function save(key: string, value: string | null) {
    try {
      await api(`/content/texts/${key}`, { method: 'PUT', body: { value } });
      setMsg({ ok: true, text: value === null ? 'Back to the default text.' : 'Saved.' });
      load();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof ApiFailure ? e.message : 'Could not save.' });
    }
  }

  // Only when nothing has loaded yet: after a save, the boxes (and what is typed in them) stay
  if (rows === null) return loadErr ? <LoadError error={loadErr} onRetry={load} /> : <Loading />;
  return (
    <div className="space-y-3">
      <Msg msg={msg} />
      {loadErr != null && <LoadError error={loadErr} onRetry={load} />}
      {rows.map((r) => (
        <TextEditor key={r.key} row={r} onSave={save} />
      ))}
    </div>
  );
}

function TextEditor({ row, onSave }: { row: TextRow; onSave: (k: string, v: string | null) => void }) {
  const [v, setV] = useState(row.value);
  useEffect(() => setV(row.value), [row.value]);
  const isSeo = /^seo\./.test(row.key);
  const limit = row.key.endsWith('.title') ? 60 : row.key.endsWith('.description') ? 160 : 0;
  return (
    <div className="card space-y-2 p-4">
      <div className="flex items-center gap-2">
        <label className="text-sm font-semibold" htmlFor={row.key}>{row.label}</label>
        {isSeo && <Pill value="ok" label="Google" />}
        {row.changed && <Pill value="pending" label="edited" />}
        {limit > 0 && <span className={`ml-auto text-xs ${v.length > limit ? 'text-red-700' : 'text-slate-500'}`}>{v.length}/{limit} letters</span>}
      </div>
      <textarea id={row.key} value={v} onChange={(e) => setV(e.target.value)} rows={v.length > 120 ? 3 : 2} className="input" />
      <div className="flex gap-2">
        <button disabled={v === row.value} onClick={() => onSave(row.key, v)} className="btn-dark py-1">Save</button>
        {row.changed && <button onClick={() => onSave(row.key, null)} className="btn-ghost py-1">Back to default</button>}
      </div>
    </div>
  );
}
