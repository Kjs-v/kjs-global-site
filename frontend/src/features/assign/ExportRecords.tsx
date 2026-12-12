'use client';
// Excel download of imported records, with filters (plan C step 2). Needs leads.download too (a protected
// permission): without it the box isn't shown, and the server refuses anyway.
import { useState } from 'react';
import { useOutcomes } from '@/features/leads/outcomes';

type Option = { value: string; label: string };

export default function ExportRecords({ categories, people, lists }: { categories: Option[]; people: Option[]; lists: Option[] }) {
  const outcomes = useOutcomes();
  const [f, setF] = useState({ result: '*', status: '', category: '', user_id: '', list_id: '', done_from: '', done_to: '' });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });

  async function download() {
    setBusy(true);
    setErr('');
    try {
      const params = new URLSearchParams();
      for (const [k, v] of Object.entries(f)) {
        if (k === 'result') { if (v !== '*') params.append(k, v); } // '' = no result yet, '*' = any
        else if (v) params.append(k, v);
      }
      const res = await fetch(`/api/v1/assign/records/export?${params}`, { headers: { 'x-requested-with': 'kjs' } });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.message ?? 'Download failed.');
      }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = 'KJS_records.xlsx';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Download failed.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card flex flex-wrap items-end gap-3 p-4 text-sm">
      <div><label className="label">Result</label>
        <select value={f.result} onChange={set('result')} className="input"><option value="*">Any</option><option value="">No result yet</option>{outcomes.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}</select>
      </div>
      <div><label className="label">Status</label>
        <select value={f.status} onChange={set('status')} className="input"><option value="">Any</option>{['new', 'assigned', 'done', 'skipped', 'call_back'].map((s) => <option key={s} value={s}>{s.replace('_', ' ')}</option>)}</select>
      </div>
      <div><label className="label">Category</label>
        <select value={f.category} onChange={set('category')} className="input"><option value="">Any</option>{categories.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
      </div>
      <div><label className="label">Person</label>
        <select value={f.user_id} onChange={set('user_id')} className="input"><option value="">Anyone</option>{people.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
      </div>
      <div><label className="label">File</label>
        <select value={f.list_id} onChange={set('list_id')} className="input"><option value="">Any</option>{lists.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
      </div>
      <div><label className="label">Finished from</label><input type="date" value={f.done_from} onChange={set('done_from')} className="input" /></div>
      <div><label className="label">to</label><input type="date" value={f.done_to} onChange={set('done_to')} className="input" /></div>
      <button onClick={download} disabled={busy} className="btn-dark">{busy ? 'Preparing…' : 'Download Excel'}</button>
      {err && <p className="w-full text-red-700">{err}</p>}
    </div>
  );
}
