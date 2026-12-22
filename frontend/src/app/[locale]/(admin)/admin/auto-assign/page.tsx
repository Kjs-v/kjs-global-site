'use client';
// Auto-assign: import buyer lists, choose each person's categories, preview, run now.
// Settings (batch size, max per day, hours) live in config/assign.ini.
import { useCallback, useEffect, useRef, useState } from 'react';
import { Msg, PageTitle, Pill } from '@/shared/ui/ui';
import { api, ApiFailure, upload } from '@/shared/lib/api';
import { type Category } from '@/features/catalogue/api';
import Loading from '@/shared/ui/Loading';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Spinner from '@/shared/ui/Spinner';

type StaffRow = {
  user_id: number; name: string; categories: string[]; is_available: boolean; checked_in: boolean;
  batches_today: number; open_batch: { size: number; done: number } | null;
  can_receive?: boolean; // false: no leads.view (or batches hidden for them), so a run skips them
};
type Overview = {
  settings: { batch_size: number; max_batches_per_day: number; work_start: string; work_end: string };
  in_hours: boolean; unassigned: Record<string, number>; staff: StaffRow[];
  lists: { id: number; name: string; rows: number; created_at: string }[];
};
type Plan = { user_id: number; name: string; categories: string[]; size: number; would_get: number; batches_today: number }[];
/** One person in a run's changes (plan E3): never saved, only for the next Run. */
type RunRow = { user_id: number; name: string; categories: string[]; size: number; on: boolean; added: boolean };

export default function AutoAssign() {
  const [o, setO] = useState<Overview | null>(null);
  const [cats, setCats] = useState<Category[]>([]);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [run, setRun] = useState<RunRow[] | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  // Which action is running (null = none). One at a time: a double click can't hand out batches twice.
  // Knowing which one keeps the Run now spinner off while only Preview or a category change runs.
  const [doing, setDoing] = useState<'run' | 'preview' | 'categories' | null>(null);
  const busy = doing !== null;

  const load = useCallback(() => {
    setLoadErr(null);
    api<Overview>('/assign/overview').then(setO).catch(setLoadErr);
    api<Category[]>('/public/categories').then(setCats).catch(setLoadErr);
    setPlan(null);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  async function importFile(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    try {
      const r = await upload<{ added: number; skipped_count: number; skipped: { row: number; reason: string }[] }>('/assign/import', new FormData(form));
      const why = r.skipped.slice(0, 5).map((s) => `row ${s.row}: ${s.reason}`).join('; ');
      setMsg({ ok: true, text: `Imported ${r.added} records.${r.skipped_count ? ` Skipped ${r.skipped_count} (${why}${r.skipped_count > 5 ? '…' : ''}).` : ''}` });
      form.reset();
      load();
    } catch (err) {
      setMsg({ ok: false, text: errorText(err, 'Import failed.') });
    }
  }

  /** Runs one action with the buttons off. On any error: say so, and load the page again, so what the server
   *  really did (e.g. batches given before a time-out) shows before anyone clicks again. */
  async function act(what: 'run' | 'preview' | 'categories', fn: () => Promise<void>, failed: string) {
    setDoing(what);
    setMsg(null);
    try {
      await fn();
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiFailure ? err.message : failed });
      load();
    } finally {
      setDoing(null);
    }
  }

  const toggleCat = (row: StaffRow, slug: string) => act('categories', async () => {
    const next = row.categories.includes(slug) ? row.categories.filter((c) => c !== slug) : [...row.categories, slug];
    await api(`/assign/staff/${row.user_id}/categories`, { method: 'POST', body: { categories: next } });
    load();
  }, 'Could not change the categories.');

  const runNow = () => act('run', async () => {
    // A save: waits up to 90 s (api()), longer than handing out every batch takes
    const r = await api<{ batches: number; given: { name: string; records: number }[] }>('/assign/run', { method: 'POST' });
    setMsg({ ok: true, text: r.batches ? `Gave ${r.given.map((g) => `${g.records} to ${g.name}`).join(', ')}.` : 'Nobody could get a batch right now (see the rules above).' });
    load();
  }, 'Could not run auto-assign.');

  // Preview opens the saved list as an editable copy: untick, add someone, change categories or how many. The
  // changes are for the next Run only; the saved list (the table below) stays as it is.
  const asked = useRef(0); // the newest preview request (older answers are dropped)
  const preview = () => act('preview', async () => {
    asked.current++; // a POST preview still on its way must not land on the fresh list
    const p = await api<Plan>('/assign/preview');
    setPlan(p);
    setRun(p.map((x) => ({ user_id: x.user_id, name: x.name, categories: x.categories, size: x.size, on: true, added: false })));
  }, 'Could not load the preview.');
  const onRun = (rows: RunRow[]) => rows.filter((r) => r.on && r.categories.length).map((r) => ({ user_id: r.user_id, categories: r.categories, size: r.size, added: r.added }));
  // Only the newest preview may show (a slower older one must not); an error keeps the editor and its changes
  const previewRun = async (rows: RunRow[]) => {
    const n = ++asked.current;
    try {
      const p = await api<Plan>('/assign/preview', { method: 'POST', body: { people: onRun(rows) } });
      if (n === asked.current) setPlan(p);
    } catch (err) {
      if (n === asked.current) setMsg({ ok: false, text: errorText(err, 'Could not load the preview.') });
    }
  };
  const runChanged = () => act('run', async () => {
    const r = await api<{ batches: number; given: { name: string; records: number }[] }>('/assign/run', { method: 'POST', body: { people: onRun(run ?? []) } });
    setMsg({ ok: true, text: r.batches ? `Gave ${r.given.map((g) => `${g.records} to ${g.name}`).join(', ')} (this run's changes only; the saved list is unchanged).` : 'Nobody could get a batch with these choices.' });
    setRun(null);
    load();
  }, 'Could not run auto-assign.');

  // The page reloaded (a category toggle, Run now, an error) while the editor is open: ask its numbers again
  useEffect(() => {
    if (run && plan === null) void previewRun(run);
  }, [run, plan]); // eslint-disable-line react-hooks/exhaustive-deps

  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (!o) return <Loading />;
  const s = o.settings;

  return (
    <div className="space-y-6">
      <PageTitle
        title="Lead auto-assign"
        sub={`Batches of ${s.batch_size} records, max ${s.max_batches_per_day} per person per day, ${s.work_start}–${s.work_end} IST. Only to people who work on leads, are checked in, receiving tasks, and have categories. (Edit config/assign.ini to change.)`}
      >
        <div className="flex gap-2">
          <button disabled={busy || run !== null} title={run ? 'Close the run editor first (Cancel)' : undefined} onClick={preview} className="btn-ghost">{doing === 'preview' && <Spinner />}Preview</button>
          <button disabled={busy || run !== null} title={run ? 'Use "Run with these" below, or Cancel' : undefined} onClick={runNow} className="btn-dark">{doing === 'run' && <Spinner />}{doing === 'run' ? 'Working…' : 'Run now'}</button>
        </div>
      </PageTitle>
      <Msg msg={msg} keep />

      {run && (
        <OneRun
          rows={run} plan={plan ?? []} cats={cats} staff={o.staff} busy={busy}
          onChange={(rows) => { setRun(rows); previewRun(rows); }}
          onRun={runChanged} onClose={() => { setRun(null); setPlan(null); }}
        />
      )}

      <div className="grid gap-3 sm:grid-cols-4">
        {cats.map((c) => (
          <div key={c.slug} className="card p-3">
            <p className="text-xs font-semibold uppercase text-slate-500">{c.name}</p>
            <p className="text-2xl font-bold">{o.unassigned[c.slug] ?? 0}</p>
            <p className="text-xs text-slate-500">records waiting</p>
          </div>
        ))}
      </div>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Staff and their categories</h2>
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500">
              <tr><th className="p-3">Name</th><th className="p-3">Categories (click to switch)</th><th className="p-3">Now</th><th className="p-3">Today</th><th className="p-3">Open batch</th></tr>
            </thead>
            <tbody>
              {o.staff.map((r) => (
                <tr key={r.user_id} className="border-t">
                  <td className="p-3 font-medium">{r.name}</td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-1">
                      {cats.map((c) => (
                        <button key={c.slug} disabled={busy} onClick={() => toggleCat(r, c.slug)}
                          className={`rounded-full px-2 py-0.5 text-xs ${r.categories.includes(c.slug) ? 'bg-ink text-white' : 'bg-white text-slate-500 ring-1 ring-slate-200'}`}>
                          {c.name}
                        </button>
                      ))}
                    </div>
                  </td>
                  <td className="p-3 space-x-1">
                    <Pill value={r.checked_in ? 'present' : 'off'} label={r.checked_in ? 'checked in' : 'not in'} />
                    <Pill value={r.is_available ? 'ok' : 'off'} label={r.is_available ? 'receiving' : 'paused'} />
                    {r.can_receive === false && <Pill value="due_soon" label="no access to My batches: skipped" />}
                  </td>
                  <td className="p-3">{r.batches_today} / {s.max_batches_per_day}</td>
                  <td className="p-3">{r.open_batch ? `${r.open_batch.done} of ${r.open_batch.size} done` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">Import buyer records</h2>
        <form method="post" onSubmit={importFile} className="card flex flex-wrap items-end gap-3 p-4">
          <div><label className="label">Excel (.xlsx) or CSV</label><input type="file" name="file" accept=".xlsx,.csv" required className="input" /></div>
          <div><label className="label">Category if the file has none</label>
            <select name="default_category" className="input"><option value="">— use the file&apos;s column —</option>{cats.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}</select>
          </div>
          <button className="btn-dark">Import</button>
          <p className="w-full text-xs text-slate-500">First row = headers. Needs a <b>Company</b> column. Also read: Contact, Email, Phone, Country, Website, Category, Notes.</p>
        </form>
        {o.lists.length > 0 && (
          <div className="card divide-y text-sm">
            {o.lists.map((l) => <div key={l.id} className="flex justify-between p-3"><span>{l.name}</span><span className="text-slate-500">{l.rows} records</span></div>)}
          </div>
        )}
      </section>
    </div>
  );
}

function OneRun({ rows, plan, cats, staff, busy, onChange, onRun, onClose }: {
  rows: RunRow[]; plan: Plan; cats: Category[]; staff: StaffRow[]; busy: boolean;
  onChange: (rows: RunRow[]) => void; onRun: () => void; onClose: () => void;
}) {
  const [add, setAdd] = useState('');
  const got = (id: number) => plan.find((p) => p.user_id === id)?.would_get;
  const rest = staff.filter((s) => s.can_receive !== false && !rows.some((r) => r.user_id === s.user_id));
  const edit = (i: number, x: Partial<RunRow>) => onChange(rows.map((r, j) => (j === i ? { ...r, ...x } : r)));
  const total = rows.filter((r) => r.on).reduce((n, r) => n + (got(r.user_id) ?? 0), 0);
  return (
    <div className="card space-y-3 p-4 text-sm">
      <p className="font-semibold">Next run: change anything below for <b>this run only</b>. The saved list (table below) stays as it is.</p>
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead className="text-left text-xs uppercase text-slate-500"><tr><th className="p-2">Run</th><th className="p-2">Person</th><th className="p-2">Categories</th><th className="p-2">How many</th><th className="p-2">Will get</th></tr></thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.user_id} className="border-t">
                <td className="p-2"><input type="checkbox" checked={r.on} onChange={(e) => edit(i, { on: e.target.checked })} aria-label={`Include ${r.name}`} /></td>
                <td className="p-2 font-medium">{r.name}{r.added && <span className="ml-1 text-xs text-gold">this run only</span>}</td>
                <td className="p-2"><div className="flex flex-wrap gap-1">{cats.map((c) => (
                  <button key={c.slug} type="button" onClick={() => edit(i, { categories: r.categories.includes(c.slug) ? r.categories.filter((x) => x !== c.slug) : [...r.categories, c.slug] })}
                    className={`rounded-full px-2 py-0.5 text-xs ${r.categories.includes(c.slug) ? 'bg-ink text-white' : 'bg-white text-slate-500 ring-1 ring-slate-200'}`}>{c.name}</button>
                ))}</div></td>
                <td className="p-2"><SizeBox key={r.size} value={r.size} onDone={(size) => edit(i, { size })} label={r.name} /></td>
                <td className="p-2">{r.on ? (got(r.user_id) ?? 'can\'t get one now') : 'left out'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <select value={add} onChange={(e) => setAdd(e.target.value)} className="input w-auto" aria-label="Add someone for this run">
          <option value="">Add someone for this run…</option>{rest.map((s) => <option key={s.user_id} value={s.user_id}>{s.name}</option>)}
        </select>
        <button type="button" disabled={!add} onClick={() => { const s = staff.find((x) => String(x.user_id) === add); if (s) onChange([...rows, { user_id: s.user_id, name: s.name, categories: s.categories, size: 20, on: true, added: true }]); setAdd(''); }} className="btn-ghost">Add</button>
        <span className="ml-auto text-slate-500">{total} records will go out, one ticket per person.</span>
        <button onClick={onClose} className="btn-ghost">Cancel</button>
        <button onClick={onRun} disabled={busy || !total} className="btn-dark">Run with these</button>
      </div>
    </div>
  );
}

/** "How many": typed freely, used when the box is left (or Enter), so clearing it to type 50 never makes 150. */
function SizeBox({ value, onDone, label }: { value: number; onDone: (n: number) => void; label: string }) {
  const [text, setText] = useState(String(value));
  const done = () => {
    const n = Math.min(500, Math.max(1, Math.floor(Number(text) || 0) || value)); // the server's limit (batch_size's own bound)
    setText(String(n));
    if (n !== value) onDone(n);
  };
  return (
    <input type="number" min={1} value={text} onChange={(e) => setText(e.target.value)} onBlur={done}
      onKeyDown={(e) => { if (e.key === 'Enter') done(); }} className="input w-20 py-1" aria-label={`How many for ${label}`} />
  );
}
