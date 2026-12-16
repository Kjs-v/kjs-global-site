'use client';
// Employee Monitoring > Laptops and alerts: is the link up, every laptop, open alerts and past unlock requests.
// Admins add and remove laptops and mark alerts done; managers see their own people's.
import { useEffect, useState } from 'react';
import PersonPicker from '@/shared/ui/PersonPicker';
import { useToast } from '@/shared/ui/Toast';
import { fmtIST, Pill } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { api, ApiFailure } from '@/shared/lib/api';
import { minutes, stateLabel, type MonitorAlert, type MonitorState, type UnlockRequest } from './monitoring';
import type { Person } from '@/shared/lib/people';
import { pokeUpdates } from '@/shared/lib/updates';
import { ALERT_LABEL, TH, useLive } from './shared';

type Laptop = {
  id: number; employee_id: string; name: string; hostname: string; state: MonitorState; online: boolean; agent_version: string | null;
  last_seen_at: string | null; last_screenshot_at: string | null; revoked_at: string | null;
};
type Answer = { link: 'ok' | 'down' | 'not_set_up'; may_change: boolean; last_attendance_at: string | null; screenshot_interval_min: number | null; laptops: Laptop[]; history_size: number };
const DECIDED: Record<string, string> = { approved: 'Approved', rejected: 'Rejected', released: 'Closed without a decision' };
const said = (e: unknown) => (e instanceof ApiFailure ? e.body.message : 'Could not save. Try again.');

export default function Laptops({ mayApprove }: { mayApprove: boolean }) {
  const list = useLive<Answer>('/monitoring/laptops', ['live'], true);
  const alerts = useLive<{ alerts: MonitorAlert[] }>('/monitoring/alerts?open_only=true', ['alerts'], true);
  const history = useLive<{ requests: UnlockRequest[] }>('/monitoring/unlock-requests?status=all', ['unlock'], mayApprove);
  const d = list.data;
  if (!d) return list.err ? <LoadError error={list.err} onRetry={list.load} /> : <Loading />;
  return (
    <>
      <Status d={d} stale={list.err !== null} />
      {/* Not taken away while the link is down: it may hold a command that is shown only once */}
      {d.may_change && <Add ok={d.link === 'ok'} />}
      {d.link === 'ok' && <List d={d} reload={list.load} />}
      <div className="grid gap-5 lg:grid-cols-2">
        <Alerts state={alerts} mayChange={d.may_change} />
        {mayApprove && <History state={history} size={d.history_size} />}
      </div>
    </>
  );
}

function Status({ d, stale }: { d: Answer; stale: boolean }) {
  const ok = d.link === 'ok' && !stale;
  const text = d.link === 'not_set_up' ? 'Employee Monitoring is not connected on this server yet.'
    : stale ? 'Could not refresh. This is the last answer.'
    : d.link === 'down' ? 'The monitoring server is not answering.'
    : 'The monitoring server is answering.';
  return (
    <section role="status" className={`card flex flex-wrap items-center gap-3 p-4 text-sm ${ok ? '' : 'bg-amber-50'}`}>
      <span className={`rounded-full px-3 py-1 font-semibold ${ok ? 'bg-emerald-100 text-emerald-900' : 'bg-amber-200 text-amber-950'}`}>{ok ? 'Connected' : 'Not connected'}</span>
      <span>{text}</span>
      {d.last_attendance_at && <span className="text-slate-600">Last attendance change {fmtIST(d.last_attendance_at)}.</span>}
      {ok && d.screenshot_interval_min !== null && <span className="text-slate-600">Screenshots every {d.screenshot_interval_min} minutes while working.</span>}
    </section>
  );
}

// How long an install link works. 'never' = until it is used or cancelled. The server checks the same bounds.
const VALIDITY: { value: string; label: string; hours: number | null }[] = [
  { value: '24', label: '1 day', hours: 24 },
  { value: '72', label: '3 days', hours: 72 },
  { value: '168', label: '7 days', hours: 168 },
  { value: '720', label: '30 days', hours: 720 },
  { value: 'custom', label: 'Custom hours', hours: null },
  { value: 'never', label: 'Never expires', hours: null },
];
const MAX_HOURS = 24 * 365 * 10;

function Add({ ok }: { ok: boolean }) {
  const toast = useToast();
  const [people, setPeople] = useState<Person[]>([]);
  const [who, setWho] = useState('');
  const [valid, setValid] = useState('72');
  const [custom, setCustom] = useState('');
  const [busy, setBusy] = useState(false);
  const [made, setMade] = useState<{ name: string; install_command: string; expires_at: string | null } | null>(null);
  const [links, setLinks] = useState(0); // bumped after a new link, so the open links list reloads
  useEffect(() => {
    api<{ people: Person[] }>('/monitoring/people').then((x) => setPeople(x.people)).catch(() => {}); // only the search box needs it
  }, []);
  const customHours = Number(custom);
  const customOk = Number.isInteger(customHours) && customHours >= 1 && customHours <= MAX_HOURS;
  const hours = valid === 'never' ? null : valid === 'custom' ? customHours : Number(valid);
  const add = () => {
    const name = people.find((x) => String(x.id) === who)?.name ?? '';
    setBusy(true);
    setMade(null);
    api<{ install_command: string; expires_at: string | null }>('/monitoring/laptops', { method: 'POST', body: { user_id: Number(who), valid_hours: hours } })
      .then((x) => { setMade({ ...x, name }); setLinks((n) => n + 1); }).catch((e) => toast(said(e), 'error')).finally(() => setBusy(false));
  };
  return (
    <>
    <section className="card space-y-3 p-4">
      <h2 className="font-bold">Add a laptop</h2>
      <div className="flex flex-wrap items-end gap-3">
        {/* Locked while asking, so a command never shows under someone else's name */}
        <div className="w-72" inert={busy}><label htmlFor="laptop-person" className="mb-1 block text-sm text-slate-600">For</label>
          <PersonPicker id="laptop-person" people={people} value={who} emptyLabel="Choose an employee" onChange={(v) => { setWho(v); setMade(null); }} /></div>
        <div className="w-40" inert={busy}><label htmlFor="laptop-valid" className="mb-1 block text-sm text-slate-600">Link works for</label>
          <select id="laptop-valid" className="input" value={valid} onChange={(e) => setValid(e.target.value)}>
            {VALIDITY.map((v) => <option key={v.value} value={v.value}>{v.label}</option>)}
          </select></div>
        {valid === 'custom' && (
          <div className="w-28" inert={busy}><label htmlFor="laptop-hours" className="mb-1 block text-sm text-slate-600">Hours</label>
            <input id="laptop-hours" className="input" type="number" min={1} max={MAX_HOURS} step={1} value={custom} onChange={(e) => setCustom(e.target.value)} /></div>
        )}
        <button className="btn-dark" disabled={!ok || !who || busy || (valid === 'custom' && !customOk)} onClick={add}>{busy ? 'Making...' : 'Make install command'}</button>
      </div>
      {valid === 'never' && <p className="text-sm text-amber-800">A link that never expires still works only once. If it is shared by mistake, cancel it below.</p>}
      {made && (
        <div className="space-y-2 text-sm">
          <p>For <strong>{made.name}</strong> only. Run this once on their laptop, in PowerShell as administrator, in the agent&apos;s folder. It works once, {made.expires_at ? <>until {fmtIST(made.expires_at)} IST</> : 'with no end date'}, and is not shown again.</p>
          <code className="block overflow-x-auto whitespace-pre rounded bg-slate-900 p-3 text-slate-100">{made.install_command}</code>
          <button className="btn-ghost" onClick={() => navigator.clipboard.writeText(made.install_command).then(() => toast('Copied'), () => toast('Could not copy. Select the text instead.', 'error'))}>Copy</button>
        </div>
      )}
    </section>
    {ok && <OpenLinks reloadKey={links} />}
    </>
  );
}

type OpenLink = { id: number; name: string | null; created_at: string; expires_at: string | null };

function OpenLinks({ reloadKey }: { reloadKey: number }) {
  const toast = useToast();
  const [rows, setRows] = useState<OpenLink[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const load = () => {
    api<{ links: OpenLink[] }>('/monitoring/laptop-links').then((x) => { setErr(null); setRows(x.links); }).catch(setErr);
  };
  useEffect(load, [reloadKey]);
  const cancel = (id: number) => {
    setBusy(id);
    api(`/monitoring/laptop-links/${id}/cancel`, { method: 'POST' })
      .then(() => toast('Link cancelled')).catch((e) => toast(said(e), 'error'))
      .finally(() => { setBusy(null); load(); });
  };
  return (
    <section className="card">
      <h2 className="border-b px-4 py-3 font-bold">Install links not used yet</h2>
      {rows === null ? (err ? <div className="p-3"><LoadError error={err} onRetry={load} /></div> : <Loading />)
        : rows.length === 0 ? <p className="px-4 py-4 text-sm text-slate-600">No open links.</p> : (
          <ul className="divide-y text-sm">
            {rows.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-2">
                <span className="flex-1 font-semibold">{r.name ?? 'Unknown person'}</span>
                <span className="text-xs text-slate-500">Made {fmtIST(r.created_at)} IST</span>
                <span>{r.expires_at ? `Works until ${fmtIST(r.expires_at)} IST` : 'Never expires'}</span>
                <button className="btn-ghost" disabled={busy !== null} onClick={() => cancel(r.id)}>{busy === r.id ? 'Cancelling...' : 'Cancel link'}</button>
              </li>
            ))}
          </ul>
        )}
    </section>
  );
}

function List({ d, reload }: { d: Answer; reload: () => void }) {
  const toast = useToast();
  const [asking, setAsking] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [removed, setRemoved] = useState(false); // also show removed ones
  const rows = d.laptops.filter((x) => removed || !x.revoked_at);
  const gone = d.laptops.length - d.laptops.filter((x) => !x.revoked_at).length;
  const remove = (id: number) => {
    setBusy(true);
    api(`/monitoring/laptops/${id}/remove`, { method: 'POST' })
      .then(() => toast('Laptop removed')).catch((e) => toast(said(e), 'error'))
      .finally(() => { setBusy(false); setAsking(null); reload(); pokeUpdates(); }); // also after an error: it may be done already
  };
  return (
    <section className="card">
      <div className="flex items-center gap-3 border-b px-4 py-3">
        <h2 className="flex-1 font-bold">Laptops</h2>
        {gone > 0 && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={removed} onChange={(e) => setRemoved(e.target.checked)} />Show removed ({gone})</label>}
      </div>
      {rows.length === 0 ? <p className="px-4 py-6 text-sm text-slate-600">No laptops yet.</p> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[52rem] text-sm tabular-nums">
            <thead className="text-left text-xs text-slate-600"><tr><th className="px-4 py-2 font-semibold">Laptop</th>{['Employee', 'State', 'Last seen', 'Last screenshot', 'Agent'].map((h) => <th key={h} className={TH}>{h}</th>)}{d.may_change && <th className="px-4 py-2 font-semibold">Action</th>}</tr></thead>
            <tbody className="divide-y">
              {rows.map((x) => (
                <tr key={x.id} className={x.revoked_at ? 'text-slate-500' : ''}>
                  <td className="px-4 py-2 font-semibold">{x.hostname}</td>
                  <td className="px-2 py-2">{x.name}</td>
                  <td className="px-2 py-2">{x.revoked_at ? `Removed ${fmtIST(x.revoked_at)}` : <>{stateLabel(x.state)}{!x.online && <span className="text-red-700"> · offline</span>}</>}</td>
                  <td className="px-2 py-2">{x.last_seen_at ? fmtIST(x.last_seen_at) : 'Never'}</td>
                  <td className="px-2 py-2">{x.last_screenshot_at ? fmtIST(x.last_screenshot_at) : '-'}</td>
                  <td className="px-2 py-2">{x.agent_version || '-'}</td>
                  {d.may_change && (
                    <td className="px-4 py-2">
                      {!x.revoked_at && (asking === x.id
                        ? <span className="flex flex-wrap items-center gap-2">Monitoring stops on it. <button className="btn-dark" disabled={busy} onClick={() => remove(x.id)}>Yes, remove</button><button className="btn-ghost" disabled={busy} onClick={() => setAsking(null)}>Cancel</button></span>
                        : <button className="btn-ghost" disabled={busy} onClick={() => setAsking(x.id)}>Remove</button>)}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Alerts({ state, mayChange }: { state: ReturnType<typeof useLive<{ alerts: MonitorAlert[] }>>; mayChange: boolean }) {
  const toast = useToast();
  const [busy, setBusy] = useState<number | null>(null);
  const done = (id: number) => {
    setBusy(id);
    api(`/monitoring/alerts/${id}/done`, { method: 'POST' }).then(() => pokeUpdates()).catch((e) => toast(said(e), 'error'))
      .finally(() => { setBusy(null); state.load(); });
  };
  const rows = state.data?.alerts ?? [];
  return (
    <section className="card">
      <h2 className="border-b px-4 py-3 font-bold">Open alerts</h2>
      {!state.data ? (state.err ? <div className="p-3"><LoadError error={state.err} onRetry={state.load} /></div> : <Loading />)
        : rows.length === 0 ? <p className="px-4 py-4 text-sm text-slate-600">No open alerts.</p> : (
          <ul className="divide-y text-sm">
            {state.err !== null && <Old load={state.load} />}
            {rows.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center gap-2 px-4 py-2">
                <Pill value={a.type.startsWith('lock') ? 'overdue' : 'due_soon'} label={ALERT_LABEL[a.type] ?? a.type} />
                <span className="font-semibold">{a.name ?? 'Monitoring server'}</span>
                <span className="text-xs text-slate-500">{fmtIST(a.created_at)} IST</span>
                {/* A waiting request is answered in Team today, not closed */}
                {mayChange && !['lock.requested', 'lock.escalated'].includes(a.type) && <button className="btn-ghost ml-auto" disabled={busy !== null} onClick={() => done(a.id)}>Mark done</button>}
              </li>
            ))}
          </ul>
        )}
    </section>
  );
}

function Old({ load }: { load: () => void }) {
  return <li role="status" className="bg-amber-50 px-4 py-2 text-amber-900">Could not refresh. This may be out of date. <button className="underline" onClick={load}>Try again</button></li>;
}

function History({ state, size }: { state: ReturnType<typeof useLive<{ requests: UnlockRequest[] }>>; size: number }) {
  const rows = (state.data?.requests ?? []).filter((r) => r.decision !== null).slice(0, size);
  return (
    <section className="card">
      <h2 className="border-b px-4 py-3 font-bold">Unlock history</h2>
      {!state.data ? (state.err ? <div className="p-3"><LoadError error={state.err} onRetry={state.load} /></div> : <Loading />)
        : rows.length === 0 ? <p className="px-4 py-4 text-sm text-slate-600">No unlock request was answered yet.</p> : (
          <ul className="divide-y text-sm">
            {state.err !== null && <Old load={state.load} />}
            {rows.map((r) => (
              <li key={r.id} className="flex flex-wrap gap-x-3 px-4 py-2">
                <span className="flex-1"><span className="font-semibold">{r.name}</span>: {minutes(r.working_gap_min)}, {r.reason_code.replace(/_/g, ' ')}</span>
                <span>{DECIDED[r.decision!] ?? r.decision}{r.comment ? `: ${r.comment}` : ''}</span>
                <span className="text-xs text-slate-500">{fmtIST(r.decided_at ?? r.requested_at)}</span>
              </li>
            ))}
          </ul>
        )}
    </section>
  );
}
