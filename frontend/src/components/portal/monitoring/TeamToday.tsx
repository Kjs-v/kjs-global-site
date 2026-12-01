'use client';
// Employee Monitoring > Team today: what needs an answer now, and everyone for one day (attendance, breaks, calls,
// leads from the CRM; live state, app in use and hours from the monitoring server). Admins see everyone; others the
// people who report to them. Each part reloads the moment the monitoring server pushes a change
// (lib/monitoring.ts), and every refresh_seconds anyway. The CRM part shows even when that server is down.
import Link from 'next/link';
import { useCallback, useMemo, useRef, useState } from 'react';
import { fmtIST, Pill, todayIST } from '@/components/portal/ui';
import { useToast } from '@/components/portal/Toast';
import Loading from '@/components/ui/Loading';
import LoadError from '@/components/ui/LoadError';
import { api, ApiFailure } from '@/lib/api';
import { minutes, type MonitorAlert, type UnlockRequest } from '@/lib/monitoring';
import { personLink } from '@/lib/person';
import { filtersFor, hasLaptops, keepLaptops, NOW_LABEL, pageOf, pick, totals, type TeamDay, type TeamPerson } from '@/lib/team';
import { pokeUpdates } from '@/lib/updates';
import { ALERT_LABEL, LINK_TEXT, NOW_STYLE, NUM, Productive, TH, useLive, type Loaded } from './shared';

export default function TeamToday({ mayView, mayApprove, who }: { mayView: boolean; mayApprove: boolean; who: string | null }) {
  const [day, setDay] = useState<string | null>(null); // null = today, also after midnight
  const unlocks = useLive<{ requests: UnlockRequest[] }>('/monitoring/unlock-requests', ['unlock'], mayApprove);
  const alerts = useLive<{ alerts: MonitorAlert[] }>('/monitoring/alerts?open_only=true', ['alerts'], mayView);
  const today = useLive<TeamDay>('/monitoring/team', ['live', 'unlock'], mayView, keepLaptops);
  const past = useLive<TeamDay>(`/monitoring/team?date=${day}`, [], mayView && day !== null, keepLaptops); // a past day doesn't change by itself
  const team = day === null ? today : past;
  return (
    <>
      {mayView && (
        <label className="flex items-center justify-end gap-2 text-sm text-slate-600">Day
          <input type="date" className="input w-44" value={day ?? todayIST()} max={todayIST()}
            onChange={(e) => setDay(!e.target.value || e.target.value === todayIST() ? null : e.target.value)} />
        </label>
      )}
      {team.data && <Tiles t={team.data} />}
      <NeedsYou unlocks={mayApprove ? unlocks : null} alerts={mayView ? alerts : null} team={mayView ? today : null} who={who} />
      {mayView && <Team key={day ?? 'today'} state={team} who={who} scroll={!unlocks.data?.requests.some((r) => r.employee_id === who)} />}
    </>
  );
}

function Tiles({ t }: { t: TeamDay }) {
  const n = totals(t);
  const tiles: [string, number | null, string?][] = [
    ['Working now', n.working], ['On a break', n.onBreak], ['Locked', n.locked], ['On leave', n.onLeave],
    ['Average productive', n.productive, '%'], ['Calls logged', n.calls], ['Late leads', n.late],
  ];
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-7">
      {tiles.filter(([, v]) => v !== null).map(([label, v, unit]) => (
        <div key={label} className="card p-4">
          <p className="text-2xl font-bold tabular-nums">{v}{unit}</p>
          <p className="text-sm text-slate-600">{label}</p>
        </div>
      ))}
    </div>
  );
}

/** A ref for the row of the person the bell named: scrolls to it once, when it first appears. */
function useShowOnce(who: string | null) {
  const shown = useRef<string | null>(null);
  return useCallback((el: HTMLElement | null) => {
    if (!el || !who || shown.current === who) return;
    shown.current = who;
    el.scrollIntoView({ block: 'center' });
  }, [who]);
}
const HERE = 'bg-amber-50 ring-2 ring-inset ring-gold';

function NeedsYou({ unlocks, alerts, team, who }: {
  unlocks: Loaded<{ requests: UnlockRequest[] }> | null; alerts: Loaded<{ alerts: MonitorAlert[] }> | null; team: Loaded<TeamDay> | null; who: string | null;
}) {
  const show = useShowOnce(who);
  const requests = unlocks?.data?.requests ?? [];
  // The request's own alerts are the request itself, shown above them
  const open = (alerts?.data?.alerts ?? []).filter((a) => !unlocks || !['lock.requested', 'lock.escalated'].includes(a.type));
  const late = (team?.data?.people ?? []).filter((p) => (p.work?.late_leads ?? 0) > 0); // always today's
  const parts = [unlocks, alerts, team].filter((s): s is NonNullable<typeof s> => s !== null);
  const waiting = parts.some((s) => !s.data && !s.err);
  const failed = parts.filter((s) => s.err);
  const empty = failed.filter((s) => !s.data);
  const retry = () => failed.forEach((s) => s.load());
  const nothing = !requests.length && !open.length && !late.length;
  return (
    <section className="card overflow-hidden">
      <h2 className="border-b px-4 py-3 font-bold">Needs you now</h2>
      {waiting ? <Loading /> : (
        <div className="divide-y">
          {empty.length > 0 ? <div className="p-3"><LoadError error={empty[0].err} onRetry={retry} /></div>
            : failed.length > 0 && <p role="status" className="bg-amber-50 px-4 py-2 text-sm text-amber-900">Could not refresh. This may be out of date. <button className="underline" onClick={retry}>Try again</button></p>}
          {requests.map((r) => <Request key={r.id} r={r} here={r.employee_id === who} show={r.employee_id === who ? show : undefined} reload={() => { unlocks!.load(); team?.load(); }} />)}
          {open.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center gap-2 px-4 py-3 text-sm">
              <Pill value={a.type.startsWith('lock') ? 'overdue' : 'due_soon'} label={ALERT_LABEL[a.type] ?? a.type} />
              <span className="font-semibold">{a.name ?? 'Monitoring server'}</span>
              <span className="ml-auto text-xs text-slate-500">{fmtIST(a.created_at)} IST</span>
            </div>
          ))}
          {late.map((p) => (
            <div key={p.user_id} className="flex flex-wrap items-center gap-2 px-4 py-3 text-sm">
              <Pill value="due_soon" label="Late leads" />
              <span><span className="font-semibold">{p.name}</span>: {p.work!.late_leads} {p.work!.late_leads === 1 ? 'enquiry' : 'enquiries'} past the time limit</span>
            </div>
          ))}
          {nothing && failed.length === 0 && <p className="px-4 py-3 text-sm text-slate-600">Nothing is waiting for you.</p>}
        </div>
      )}
    </section>
  );
}

function Request({ r, here, show, reload }: { r: UnlockRequest; here: boolean; show?: (el: HTMLElement | null) => void; reload: () => void }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [comment, setComment] = useState('');
  const decide = (decision: 'approved' | 'rejected') => {
    setBusy(true);
    api(`/monitoring/unlock-requests/${r.id}/decision`, { method: 'POST', body: { decision, comment: comment || null } })
      .then(() => { toast(decision === 'approved' ? `${r.name}'s laptop is unlocking` : 'Unlock rejected'); pokeUpdates(); })
      .catch((e) => toast(e instanceof ApiFailure ? e.body.message : 'Could not save. Try again.', 'error'))
      .finally(() => { setBusy(false); reload(); }); // also after an error: it may have been decided already
  };
  return (
    <div ref={show} className={`flex flex-wrap items-center gap-3 px-4 py-3 text-sm ${here ? HERE : ''}`}>
      <span className="rounded-full bg-red-800 px-2.5 py-0.5 text-xs font-semibold text-white">Locked</span>
      <div className="min-w-56 flex-1">
        <p><span className="font-semibold">{r.name}</span>: closed {minutes(r.working_gap_min)} of working time {r.escalated && <Pill value="overdue" label="escalated" />}</p>
        <p className="text-slate-600">{r.hostname} · {fmtIST(r.closed_at)} to {fmtIST(r.reopened_at)} · {r.reason_code.replace(/_/g, ' ')}{r.reason_text ? `: ${r.reason_text}` : ''}</p>
      </div>
      <input className="input w-52" placeholder="Comment (optional)" maxLength={1000} value={comment} onChange={(e) => setComment(e.target.value)} aria-label={`Comment for ${r.name}`} />
      <button className="btn-dark" disabled={busy} onClick={() => decide('approved')}>Approve</button>
      <button className="btn-ghost" disabled={busy} onClick={() => decide('rejected')}>Reject</button>
    </div>
  );
}

function Team({ state, who, scroll }: { state: Loaded<TeamDay>; who: string | null; scroll: boolean }) {
  const [filter, setFilter] = useState('all');
  const [q, setQ] = useState('');
  const [page, setPage] = useState<number | null>(null); // null = not chosen: the page of the person a bell named
  const t = state.data;
  const filters = useMemo(() => (t ? filtersFor(t) : []), [t]);
  const chosen = filters.some((f) => f.key === filter) ? filter : 'all'; // e.g. "No laptop" while that is not known
  const rows = useMemo(() => (t ? pick(t.people, chosen, q) : []), [t, chosen, q]);
  if (!t) return state.err ? <LoadError error={state.err} onRetry={state.load} /> : <Loading />;
  const size = t.page_size;
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const at = Math.min(page ?? pageOf(rows, who && /^\d+$/.test(who) ? Number(who) : null, size), pages - 1);
  return (
    <section className="card">
      <div className="flex flex-wrap items-center gap-3 border-b px-4 py-3">
        <h2 className="flex-1 font-bold">All employees, A to Z</h2>
        <input className="input w-52" placeholder="Search name or department" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} aria-label="Search name or department" />
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Show">
          {filters.map((f) => (
            <button key={f.key} aria-pressed={chosen === f.key} onClick={() => { setFilter(f.key); setPage(0); }}
              className={`rounded-lg px-3 py-2 text-sm font-semibold ${chosen === f.key ? 'bg-ink text-white' : 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50'}`}>{f.label}</button>
          ))}
        </div>
      </div>
      {t.link !== 'ok' && <p role="status" className="border-b bg-amber-50 px-4 py-2 text-sm text-amber-900">{LINK_TEXT[t.link]}</p>}
      {state.err !== null && <p role="status" className="border-b bg-amber-50 px-4 py-2 text-sm text-amber-900">Could not refresh. This is the last answer. <button className="underline" onClick={state.load}>Try again</button></p>}
      {rows.length === 0 ? <p className="px-4 py-6 text-sm text-slate-600">No one matches.</p> : <Table t={t} rows={rows.slice(at * size, (at + 1) * size)} who={who} scroll={scroll} />}
      {pages > 1 && (
        <div className="flex items-center justify-end gap-3 border-t px-4 py-3 text-sm">
          <button className="btn-ghost" disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</button>
          <span>Page {at + 1} of {pages}</span>
          <button className="btn-ghost" disabled={at === pages - 1} onClick={() => setPage(at + 1)}>Next</button>
        </div>
      )}
    </section>
  );
}

function Table({ t, rows, who, scroll }: { t: TeamDay; rows: TeamPerson[]; who: string | null; scroll: boolean }) {
  const show = useShowOnce(who);
  const laptops = hasLaptops(t);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[64rem] text-sm tabular-nums">
        <thead className="text-left text-xs text-slate-600">
          <tr>
            <th className="px-4 py-2 font-semibold">Employee</th>
            {t.today && <th className={TH}>Now</th>}
            {t.today && laptops && <th className={TH}>Using</th>}
            {t.sees.attendance && <><th className={`${TH} text-right`}>In</th><th className={`${TH} text-right`}>Out</th><th className={`${TH} text-right`}>Worked</th><th className={`${TH} text-right`}>Break</th></>}
            {laptops && <><th className={`${TH} text-right`}>Active</th><th className={`${TH} text-right`}>Idle</th><th className={TH}>Productive</th></>}
            {t.sees.work && <><th className={`${TH} text-right`}>Calls</th><th className={`${TH} text-right`}>Emails</th><th className={`${TH} text-right`}>Tasks done</th>{t.today && <th className="px-4 py-2 text-right font-semibold">Late leads</th>}</>}
          </tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((p) => {
            const here = String(p.user_id) === who;
            const d = p.laptop?.day ?? null;
            return (
              <tr key={p.user_id} ref={here && scroll ? show : undefined} className={here ? HERE : ''}>
                <td className="px-4 py-2"><Link className="font-semibold underline-offset-2 hover:underline" href={personLink(p.user_id, t.today ? null : t.day)}>{p.name}</Link><p className="text-xs text-slate-600">{[p.job_title, p.department].filter(Boolean).join(' · ') || '-'}</p></td>
                {t.today && <td className="px-2 py-2">{p.now && <span className={`inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${NOW_STYLE[p.now]}`}>{NOW_LABEL[p.now]}</span>}{laptops && <LaptopNote p={p} />}</td>}
                {t.today && laptops && <td className="max-w-40 truncate px-2 py-2 text-slate-600" title={p.laptop?.using ?? undefined}>{p.laptop?.using ?? '-'}</td>}
                {t.sees.attendance && <><td className={NUM}>{p.attendance?.check_in ?? '-'}</td><td className={NUM}>{p.attendance?.check_out ?? '-'}</td><td className={NUM}>{p.attendance?.worked_min ? minutes(p.attendance.worked_min) : '-'}</td><td className={NUM}>{p.attendance?.break_min ? minutes(p.attendance.break_min) : '-'}</td></>}
                {laptops && <><td className={NUM}>{d ? minutes(d.active_min) : '-'}</td><td className={NUM}>{d ? minutes(d.idle_min) : '-'}</td><td className="px-2 py-2"><Productive pct={d?.productive_pct ?? null} /></td></>}
                {t.sees.work && <><td className={NUM}>{p.work?.calls ?? '-'}</td><td className={NUM}>{p.work?.emails ?? '-'}</td><td className={NUM}>{p.work?.tasks_done ?? '-'}</td>{t.today && <td className={`px-4 py-2 text-right font-semibold ${p.work?.late_leads ? 'text-red-700' : ''}`}>{p.work?.late_leads || '-'}</td>}</>}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function LaptopNote({ p }: { p: TeamPerson }) {
  if (!p.laptop) return <p className="mt-0.5 text-xs text-slate-500">No laptop</p>;
  if (p.laptop.online || (p.now !== 'WORKING' && p.now !== 'IN' && p.now !== 'LOCKED')) return null;
  return <p className="mt-0.5 text-xs text-red-700">Laptop offline{p.laptop.last_seen_at ? ` since ${fmtIST(p.laptop.last_seen_at)}` : ''}</p>;
}
