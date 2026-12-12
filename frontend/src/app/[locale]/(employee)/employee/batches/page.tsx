'use client';
// My batches: buyer records given to me automatically. Pick a result for each one (and a day, for "call back").
import { useCallback, useEffect, useState } from 'react';
import { fmtDay, PageTitle, Pill } from '@/shared/ui/ui';
import { api, ApiFailure } from '@/shared/lib/api';
import { type BatchInfo, type BuyerRecord, type CallBack } from '@/features/assign/api';
import { useOutcomes } from '@/features/leads/outcomes';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';

/** Today in India (the server's day), as YYYY-MM-DD, moved by `add` days. */
function indiaDay(add = 0) {
  const d = new Date(Date.now() + add * 86_400_000);
  return d.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
}

export default function MyBatches() {
  const [batches, setBatches] = useState<BatchInfo[] | null>(null);
  const [callBacks, setCallBacks] = useState<CallBack[]>([]);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const load = useCallback(() => {
    setLoadErr(null);
    // Call-backs failing to load must never hide the batch itself
    Promise.all([api<BatchInfo[]>('/assign/my-batches'), api<CallBack[]>('/assign/my-call-backs').catch(() => [] as CallBack[])])
      .then(([b, c]) => { setBatches(b); setCallBacks(c); })
      .catch(setLoadErr);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (batches === null) return <Loading />;
  const open = batches.find((b) => b.status === 'open');
  const past = batches.filter((b) => b.status !== 'open');
  const due = callBacks.filter((c) => c.due);
  // Worked records of finished batches that aren't a lead yet: "Make a lead" stays possible after the batch closes
  const toLead = past.flatMap((b) => b.records).filter((r) => r.status === 'done' && !r.lead_id && r.result);
  const later = callBacks.filter((c) => !c.due);

  return (
    <div className="space-y-6">
      <PageTitle title="My batches" sub="Records come to you automatically while you are checked in and receiving tasks." />
      {due.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold">Call back today</h2>
          {due.map((r) => <RecordCard key={r.id} r={r} onDone={load} canUndo={false} />)}
        </section>
      )}
      {!open && <p className="card p-6 text-sm text-slate-500">No open batch. A new one arrives when records are waiting in your categories.</p>}
      {open && (
        <section className="space-y-3">
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-bold">Batch of {fmtDay(open.day)}</h2>
            <span className="text-sm text-slate-500">{open.done} of {open.size} done</span>
            <div className="h-2 flex-1 overflow-hidden rounded bg-slate-100"><div className="h-2 bg-gold" style={{ width: `${(open.done / open.size) * 100}%` }} /></div>
          </div>
          {/* Its call-backs show in the call-back lists, not twice */}
          {open.records.filter((r) => r.status !== 'call_back').map((r) => <RecordCard key={r.id} r={r} onDone={load} canUndo />)}
        </section>
      )}
      {later.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold">Call backs coming up</h2>
          {/* Workable any time: the buyer may ring first, or the day was wrong */}
          {later.map((r) => <RecordCard key={r.id} r={r} onDone={load} canUndo={false} />)}
        </section>
      )}
      {toLead.length > 0 && <MakeLeads records={toLead} onDone={load} />}
      {past.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-lg font-bold">Finished</h2>
          <div className="card divide-y text-sm">
            {past.map((b) => <div key={b.id} className="flex justify-between p-3"><span>{fmtDay(b.day, true)}</span><span className="text-slate-500">{b.done} of {b.size} records</span></div>)}
          </div>
        </section>
      )}
    </div>
  );
}

/** Finished records with a worked result (someone answered): one click makes each a lead of mine. */
function MakeLeads({ records, onDone }: { records: BuyerRecord[]; onDone: () => void }) {
  const outcomes = useOutcomes();
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(0);
  const label = (k: string) => outcomes.find((o) => o.key === k);
  const rows = records.filter((r) => label(r.result)?.kind === 'worked' && r.result !== 'no_reply');
  if (!rows.length) return null;

  async function make(id: number) {
    setErr('');
    setBusy(id);
    try {
      await api(`/assign/records/${id}/make-lead`, { method: 'POST' });
      onDone();
    } catch (e) {
      setErr(e instanceof ApiFailure ? e.message : 'Could not make the lead.');
    } finally {
      setBusy(0);
    }
  }

  return (
    <section className="space-y-2">
      <h2 className="text-lg font-bold">Worked, not a lead yet</h2>
      <div className="card divide-y text-sm">
        {rows.map((r) => (
          <div key={r.id} className="flex items-center justify-between gap-3 p-3">
            <span><span className="font-semibold">{r.company}</span><span className="text-slate-500"> · {label(r.result)?.label}{r.outcome && ` · ${r.outcome}`}</span></span>
            <button onClick={() => make(r.id)} disabled={busy !== 0} className="btn-ghost shrink-0">Make a lead</button>
          </div>
        ))}
      </div>
      {err && <p className="text-sm text-red-700">{err}</p>}
    </section>
  );
}

function RecordCard({ r, onDone, canUndo }: { r: BuyerRecord; onDone: () => void; canUndo: boolean }) {
  const outcomes = useOutcomes(); // the one list, from the server (plan C)
  const [outcome, setOutcome] = useState(r.outcome);
  const [result, setResult] = useState(r.result);
  const [day, setDay] = useState(r.call_back_on ?? '');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const finished = r.status === 'done' || r.status === 'skipped';

  async function save(body: Record<string, unknown>) {
    setErr('');
    setBusy(true);
    try {
      await api(`/assign/records/${r.id}`, { method: 'PATCH', body });
      onDone();
    } catch (e) {
      setErr(e instanceof ApiFailure ? e.message : 'Could not save.');
    } finally {
      setBusy(false);
    }
  }

  async function makeLead() {
    setErr('');
    setBusy(true);
    try {
      await api(`/assign/records/${r.id}/make-lead`, { method: 'POST' });
      onDone();
    } catch (e) {
      setErr(e instanceof ApiFailure ? e.message : 'Could not make the lead.');
    } finally {
      setBusy(false);
    }
  }

  function saveResult() {
    if (r.lead_id) return save({ status: r.status, outcome }); // a lead now: only its note changes
    if (!result) return setErr('Pick a result first.');
    if (result === 'call_back' && !day) return setErr('Pick the day to call back.');
    // The server sets the status from the result; "done" is only what the form needs to send
    save({ status: 'done', outcome, result, ...(result === 'call_back' ? { call_back_on: day } : {}) });
  }

  const label = r.status === 'assigned' ? 'to do' : r.status === 'call_back' ? 'call back' : r.status;
  return (
    <div className={`card space-y-2 p-4 ${finished ? 'opacity-70' : ''}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">{r.company}</span>
        {r.country && <span className="text-sm text-slate-500">· {r.country}</span>}
        <span className="text-xs text-slate-500">{r.category}</span>
        {r.status === 'call_back' && r.call_back_on && <span className="text-xs text-slate-500">call on {fmtDay(r.call_back_on)}</span>}
        <span className="ml-auto"><Pill value={finished ? (r.status === 'done' ? 'done' : 'off') : 'todo'} label={label} /></span>
      </div>
      <div className="flex flex-wrap gap-x-4 text-sm">
        {r.contact_name && <span>{r.contact_name}</span>}
        {r.email && <a href={`mailto:${r.email}`} className="underline">{r.email}</a>}
        {r.phone && <a href={`tel:${r.phone}`} className="underline">{r.phone}</a>}
        {r.website && <a href={r.website.startsWith('http') ? r.website : `https://${r.website}`} target="_blank" rel="noreferrer" className="underline">{r.website}</a>}
      </div>
      {r.notes && <p className="whitespace-pre-line text-sm text-slate-600">{r.notes}</p>}
      <div className="flex flex-wrap gap-2">
        <select value={result} onChange={(e) => setResult(e.target.value)} disabled={!!r.lead_id} title={r.lead_id ? 'A lead now: only the note can change' : undefined} className="input w-auto" aria-label="Result">
          <option value="">Result…</option>
          {outcomes.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
        </select>
        {result === 'call_back' && !r.lead_id && (
          <input type="date" value={day} min={indiaDay(1)} onChange={(e) => setDay(e.target.value)} className="input w-auto" aria-label="Call back on" />
        )}
        <input value={outcome} onChange={(e) => setOutcome(e.target.value)} maxLength={300} placeholder="Note: e.g. emailed catalogue, wants samples" className="input min-w-[14rem] flex-1" />
        <button onClick={saveResult} disabled={busy} className="btn-dark">Save</button>
        {!r.lead_id && (r.status === 'done' || r.status === 'call_back') && r.result !== 'no_reply' && outcomes.find((o) => o.key === r.result)?.kind === 'worked' && (
          <button onClick={makeLead} disabled={busy} className="btn-ghost">Make a lead</button>
        )}
        {r.lead_id && <span className="self-center text-sm text-slate-500">Lead #{r.lead_id}</span>}
        {canUndo && finished && (
          <button onClick={() => save({ status: 'assigned', outcome })} disabled={busy} className="btn-ghost">Undo</button>
        )}
      </div>
      {err && <p className="text-sm text-red-700">{err}</p>}
    </div>
  );
}
