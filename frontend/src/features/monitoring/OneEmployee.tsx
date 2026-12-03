'use client';
// Employee Monitoring > One employee: one person's whole day. Their laptop (hours, apps, sites, locks), attendance and
// breaks, work in the CRM, and everything in order. Screenshots: admins only, loaded on demand because every look is
// written to the activity log. The CRM part shows even when the monitoring server is down.
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import PersonPicker from '@/shared/ui/PersonPicker';
import { EmptyState, fmtDay, fmtIST, Pill, todayIST } from '@/shared/ui/ui';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { api } from '@/shared/lib/api';
import { minutes } from './monitoring';
import { screenName } from './open-items';
import type { Person } from '@/shared/lib/people';
import { clock, hasLaptop, hoursShown, keepLaptop, pastDay, personLink, segments, shotsGone, type Kind, type PersonDay } from './person';
import { NOW_LABEL } from './team';
import OpenItems from './OpenItems';
import { ALERT_LABEL, NOW_STYLE, PRINT, useLive } from './shared';

const FALLBACK_PAGE_SIZE = 10; // timeline lines per page if the server sends none (the real value is in monitoring_link.ini)
const SHOTS_SHOWN = 24;
const KIND: Record<Kind, { label: string; color: string }> = {
  productive: { label: 'Productive', color: 'bg-forest' }, neutral: { label: 'Neutral', color: 'bg-slate-400' },
  unproductive: { label: 'Unproductive', color: 'bg-red-600' }, idle: { label: 'Idle', color: 'bg-slate-200' }, break: { label: 'Break', color: 'bg-amber-400' },
};
const FROM = { crm: 'CRM', attendance: 'Attendance', laptop: 'Laptop' };
const LINK = {
  stale: 'The monitoring server is not answering. Laptop data below is the last answer; the rest is fresh.',
  down: 'The monitoring server is not answering, so laptop data is missing for now. The rest is complete.',
  not_set_up: 'Employee Monitoring is not connected on this server yet. The rest is complete.',
};
const DECIDED: Record<string, string> = { approved: 'Approved', rejected: 'Rejected', released: 'Closed without a decision' };
const time = (iso: string) => new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });

export default function OneEmployee({ id, date }: { id: string | null; date: string | null }) {
  const router = useRouter();
  const day = pastDay(date, todayIST()); // in the address; null = today, also after midnight
  const [people, setPeople] = useState<Person[]>([]);
  useEffect(() => {
    api<{ people: Person[] }>('/monitoring/people').then((d) => setPeople(d.people)).catch(() => {}); // only the search box needs it
  }, []);
  const known = id !== null && /^[1-9]\d{0,9}$/.test(id) ? id : null;
  return (
    <>
      <div className="flex flex-wrap items-end gap-3 print:hidden">
        <div className="w-72">
          <label htmlFor="monitor-person" className="mb-1 block text-sm text-slate-600">Employee</label>
          <PersonPicker id="monitor-person" people={people} value={known ?? ''} emptyLabel="Choose an employee"
            onChange={(v) => router.push(personLink(v, day))} />
        </div>
        <label className="text-sm text-slate-600"><span className="mb-1 block">Day</span>
          <DayInput day={day ?? todayIST()} onPick={(v) => router.replace(personLink(known, pastDay(v, todayIST())))} />
        </label>
        {known && <button className="btn-ghost ml-auto" onClick={() => window.print()}>Print this day</button>}
      </div>
      {known ? <Day key={`${known} ${day}`} id={known} day={day} /> : <EmptyState title="Choose an employee" text="Or click a name in Team today." />}
    </>
  );
}

const TYPING_MS = 600;

/** A date box that keeps what is being typed and only then changes the address: the year 2025 is typed as 0002, 0020... */
function DayInput({ day, onPick }: { day: string; onPick: (day: string) => void }) {
  const [draft, setDraft] = useState<string | null>(null); // null = not typing
  useEffect(() => {
    if (draft === null) return;
    const t = setTimeout(() => { setDraft(null); if (draft >= '2000') onPick(draft); }, TYPING_MS);
    return () => clearTimeout(t);
  });
  return <input type="date" className="input w-44" value={draft ?? day} max={todayIST()} onChange={(e) => setDraft(e.target.value)} />;
}

function Day({ id, day }: { id: string; day: string | null }) {
  const path = `/monitoring/people/${id}${day ? `?date=${day}` : ''}`;
  const { data: p, err, load } = useLive<PersonDay>(path, day ? [] : ['live', 'unlock', 'alerts'], true, keepLaptop);
  if (!p) return err ? <LoadError error={err} onRetry={load} /> : <Loading />;
  const d = p.laptop?.day ?? null;
  const live = p.laptop?.live ?? null;
  const device = live?.devices?.[0];
  const tiles: [string, string | null][] = [
    ['Worked', p.attendance ? minutes(p.attendance.worked_min) : null],
    ['Break', p.attendance ? minutes(p.attendance.break_min) : null],
    ['Active on laptop', d ? minutes(d.active_min) : null],
    ['Idle', d ? minutes(d.idle_min) : null],
    ['Productive', d && d.productive_pct !== null ? `${Math.round(d.productive_pct)}%` : null],
    ['Locks', d ? String(d.lock_count) : null],
  ];
  return (
    <>
      <section className="card flex flex-wrap items-center gap-3 p-4">
        <div className="flex-1">
          <h2 className="text-xl font-bold">{p.user.name}</h2>
          <p className="text-sm text-slate-600">
            {[p.user.job_title, p.user.department, p.user.manager && `reports to ${p.user.manager}`, p.user.status !== 'active' && 'not active'].filter(Boolean).join(' · ') || '-'}
          </p>
          <p className="text-sm text-slate-600">
            {fmtDay(p.day, true)}
            {p.today && device && ` · Laptop ${device.hostname}, ${live!.online ? 'online' : 'offline'}${device.last_seen_at ? `, last seen ${fmtIST(device.last_seen_at)}` : ''}`}
          </p>
        </div>
        {p.now && <span className={`rounded-full px-3 py-1 text-sm font-semibold ${NOW_STYLE[p.now]}`}>{NOW_LABEL[p.now]}</span>}
      </section>
      {p.link !== 'ok' && <p role="status" className="rounded bg-amber-50 px-4 py-2 text-sm text-amber-900">{LINK[p.link]}</p>}
      {err !== null && <p role="status" className="rounded bg-amber-50 px-4 py-2 text-sm text-amber-900">Could not refresh. This is the last answer. <button className="underline" onClick={load}>Try again</button></p>}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        {tiles.filter(([, v]) => v !== null).map(([label, v]) => (
          <div key={label} className="card p-4"><p className="text-2xl font-bold tabular-nums">{v}</p><p className="text-sm text-slate-600">{label}</p></div>
        ))}
      </div>
      {hasLaptop(p) && <Bar p={p} />}
      <div className="grid gap-5 lg:grid-cols-3">
        {hasLaptop(p) && <Top title="Apps used" rows={d?.top_apps ?? []} />}
        {hasLaptop(p) && <Top title="Websites visited" rows={d?.top_sites ?? []} />}
        {p.work && <Work p={p} />}
      </div>
      {p.sees.screenshots && hasLaptop(p) && <Screenshots key={p.day} p={p} />}
      <Timeline p={p} />
      {p.sees.screenshots && hasLaptop(p) && <OpenItems key={`open ${p.user.id} ${p.day}`} p={p} />}
      {p.lists && <LeadsTasks p={p} lists={p.lists} />}
      {p.week && <Week week={p.week} />}
      {p.laptop && <Locks laptop={p.laptop} />}
    </>
  );
}

function Box({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="card overflow-hidden break-inside-avoid">
      <div className="border-b px-4 py-3"><h3 className="font-bold">{title}</h3>{note && <p className="text-sm text-slate-600">{note}</p>}</div>
      {children}
    </section>
  );
}
const Empty = ({ text }: { text: string }) => <p className="px-4 py-4 text-sm text-slate-600">{text}</p>;

const ON_BAR: Kind[] = ['productive', 'unproductive', 'break']; // idle and neutral time are left out of the bar

function Bar({ p }: { p: PersonDay }) {
  const all = segments(p);
  const list = all.filter((s) => ON_BAR.includes(s.kind));
  const { from, to } = hoursShown(list);
  const pct = (m: number) => `${((m - from) / (to - from)) * 100}%`;
  const step = to - from > 12 * 60 ? 120 : 60; // a label every hour; every 2 hours on a very long day
  const ticks = Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, i) => from + i * step);
  return (
    <Box title={`The day, ${clock(from)} to ${clock(to)}`} note={p.laptop?.cut ? 'A very busy day: the earliest activity is not shown here. The totals are complete.' : undefined}>
      {all.length === 0 ? <Empty text="No activity was recorded on a laptop this day." /> : (
        <div className="p-4">
          <div className={`relative h-8 overflow-hidden rounded bg-slate-50 ring-1 ring-inset ring-slate-200 ${PRINT}`} role="img" aria-label="Activity through the day">
            {ticks.slice(1, -1).map((m) => <span key={`t${m}`} className="absolute inset-y-0 w-px bg-slate-200" style={{ left: pct(m) }} aria-hidden />)}
            {list.map((s, i) => (
              <span key={i} title={`${KIND[s.kind].label}, ${clock(s.from)} to ${clock(s.to)}`} className={`absolute inset-y-0 ${KIND[s.kind].color}`}
                style={{ left: pct(s.from), width: `${((s.to - s.from) / (to - from)) * 100}%` }} />
            ))}
          </div>
          <div className="mt-1 flex justify-between text-xs tabular-nums text-slate-600">{ticks.map((m) => <span key={m}>{clock(m)}</span>)}</div>
          <div className={`mt-3 flex flex-wrap gap-4 text-xs text-slate-700 ${PRINT}`}>
            {ON_BAR.map((kind) => KIND[kind]).map((k) => <span key={k.label} className="flex items-center gap-1.5"><span className={`h-3 w-3 rounded-sm ring-1 ring-inset ring-slate-300 ${k.color}`} aria-hidden />{k.label}</span>)}
          </div>
        </div>
      )}
    </Box>
  );
}

function Top({ title, rows }: { title: string; rows: { name: string; minutes: number }[] }) {
  const most = Math.max(1, ...rows.map((r) => r.minutes));
  return (
    <Box title={title}>
      {rows.length === 0 ? <Empty text="Nothing recorded." /> : (
        <ul className={`space-y-2 p-4 text-sm ${PRINT}`}>
          {rows.map((r) => (
            <li key={r.name}>
              <p className="flex justify-between gap-2"><span className="truncate" title={r.name}>{r.name}</span><span className="tabular-nums text-slate-600">{minutes(r.minutes)}</span></p>
              <span className="mt-1 block h-1.5 rounded bg-slate-100" aria-hidden><span className="block h-1.5 rounded bg-forest" style={{ width: `${(r.minutes / most) * 100}%` }} /></span>
            </li>
          ))}
        </ul>
      )}
    </Box>
  );
}

function Work({ p }: { p: PersonDay }) {
  const w = p.work!;
  const rows: [string, number][] = [['Calls logged', w.calls], ['Emails logged', w.emails], ['Notes added', w.notes], ['Tasks finished', w.tasks_done],
    ...(p.today ? [['Open leads', w.open_leads], ['Late leads', w.late_leads]] as [string, number][] : [])];
  return (
    <Box title="Work in the CRM">
      <dl className="divide-y text-sm">
        {rows.map(([k, v]) => <div key={k} className="flex justify-between px-4 py-2"><dt>{k}</dt><dd className={`font-semibold tabular-nums ${k === 'Late leads' && v ? 'text-red-700' : ''}`}>{v}</dd></div>)}
      </dl>
    </Box>
  );
}

function Timeline({ p }: { p: PersonDay }) {
  const [page, setPage] = useState(0);
  const [only, setOnly] = useState<'all' | keyof typeof FROM>('all');
  const rows = p.timeline.filter((i) => only === 'all' || i.from === only);
  const size = p.timeline_page_size || FALLBACK_PAGE_SIZE;
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const at = Math.min(page, pages - 1); // a reload can bring fewer lines
  const onPage = (n: number) => n >= at * size && n < (at + 1) * size;
  return (
    <Box title="Everything in order, newest first">
      <div className="flex flex-wrap gap-1.5 border-b px-4 py-2 print:hidden" role="group" aria-label="Show">
        {(['all', 'laptop', 'crm', 'attendance'] as const).map((k) => (
          <button key={k} aria-pressed={only === k} onClick={() => { setOnly(k); setPage(0); }}
            className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${only === k ? 'bg-ink text-white' : 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50'}`}>{k === 'all' ? 'All' : FROM[k]}</button>
        ))}
      </div>
      {rows.length === 0 ? <Empty text="Nothing this day." /> : (
        <ol className="divide-y text-sm">
          {rows.map((i, n) => (
            <li key={`${i.at}-${n}`} className={`gap-3 px-4 py-2 ${onPage(n) ? 'flex' : 'hidden print:flex'}`}>
              <span className="w-12 shrink-0 tabular-nums text-slate-600">{time(i.at)}</span>
              <span className="w-24 shrink-0 text-slate-500">{FROM[i.from]}</span>
              <span className="min-w-0 flex-1 break-words">{i.text}{i.minutes !== undefined && <span className="text-slate-500"> · {minutes(i.minutes)}</span>}</span>
            </li>
          ))}
        </ol>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-end gap-2 border-t px-4 py-2 text-sm print:hidden">
          <button className="btn-ghost" disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</button>
          <span className="tabular-nums">Page {at + 1} of {pages}</span>
          <button className="btn-ghost" disabled={at === pages - 1} onClick={() => setPage(at + 1)}>Next</button>
        </div>
      )}
    </Box>
  );
}

type Shot = { id: string; taken_at: string; monitor_count: number; monitor?: number | null };
const shotLabel = (s: Shot) => [time(s.taken_at), screenName(s)].filter(Boolean).join(', ');

function Screenshots({ p }: { p: PersonDay }) {
  const [shots, setShots] = useState<Shot[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [shown, setShown] = useState(SHOTS_SHOWN);
  const [open, setOpen] = useState<number | null>(null);
  const base = `/monitoring/people/${p.user.id}/screenshots`;
  const load = () => {
    setBusy(true);
    setErr(null);
    api<{ screenshots: Shot[] }>(`${base}?date=${p.day}`).then((d) => setShots(d.screenshots)).catch(setErr).finally(() => setBusy(false));
  };
  const gone = p.laptop ? shotsGone(p.day, todayIST(), p.laptop.kept.screenshots_days) : false;
  return (
    <div className="print:hidden">
      <Box title="Screenshots" note="Only admins see them. Every look is written to the activity log with your name.">
        {gone ? <Empty text={`Screenshots are kept for ${p.laptop!.kept.screenshots_days} days. This day's are no longer kept.`} />
          : err !== null ? <div className="p-3"><LoadError error={err} onRetry={load} /></div>
          : shots === null ? <div className="p-4"><button className="btn-dark" disabled={busy} onClick={load}>{busy ? 'Loading...' : 'Show screenshots'}</button></div>
          : shots.length === 0 ? <Empty text="No screenshots this day." /> : (
            <div className="space-y-3 p-4">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
                {shots.slice(0, shown).map((s, i) => (
                  <button key={s.id} onClick={() => setOpen(i)} className="overflow-hidden rounded border text-left hover:ring-2 hover:ring-forest">
                    {/* eslint-disable-next-line @next/next/no-img-element -- private picture behind the login, never optimised or stored */}
                    <img loading="lazy" src={`/api/v1${base}/${s.id}/thumb`} alt={`Screen at ${shotLabel(s)}`} className="aspect-video w-full bg-slate-100 object-cover" />
                    <span className="block px-2 py-1 text-xs tabular-nums">{shotLabel(s)}</span>
                  </button>
                ))}
              </div>
              {shots.length > shown && <button className="btn-ghost" onClick={() => setShown(shown + SHOTS_SHOWN)}>Show more ({shots.length - shown} left)</button>}
            </div>
          )}
      </Box>
      {open !== null && shots && <Viewer src={`/api/v1${base}/${shots[open].id}/full`} label={[p.user.name, `${fmtIST(shots[open].taken_at)} IST`, screenName(shots[open])].filter(Boolean).join(', ')}
        onPrev={open > 0 ? () => setOpen(open - 1) : null} onNext={open < shots.length - 1 ? () => setOpen(open + 1) : null} onClose={() => setOpen(null)} />}
    </div>
  );
}

function Viewer({ src, label, onPrev, onNext, onClose }: { src: string; label: string; onPrev: (() => void) | null; onNext: (() => void) | null; onClose: () => void }) {
  const [bad, setBad] = useState<string | null>(null); // the picture that could not be loaded
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowLeft') onPrev?.();
      if (e.key === 'ArrowRight') onNext?.();
    };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  });
  return (
    <div role="dialog" aria-modal="true" aria-label={label} className="fixed inset-0 z-50 flex flex-col bg-black/90 p-3 text-white">
      <div className="flex flex-wrap items-center gap-2 pb-2 text-sm">
        <span className="flex-1">{label}</span>
        <button className="rounded border border-white/40 px-3 py-1.5 disabled:opacity-40" disabled={!onPrev} onClick={() => onPrev?.()}>Previous</button>
        <button className="rounded border border-white/40 px-3 py-1.5 disabled:opacity-40" disabled={!onNext} onClick={() => onNext?.()}>Next</button>
        <button autoFocus className="rounded border border-white/40 px-3 py-1.5" onClick={onClose}>Close</button>
      </div>
      {bad === src ? <p className="m-auto">This picture could not be loaded, or is no longer kept.</p>
        // eslint-disable-next-line @next/next/no-img-element -- private picture behind the login, never optimised or stored
        : <img key={src} src={src} alt={label} onError={() => setBad(src)} className="min-h-0 flex-1 object-contain" />}
    </div>
  );
}

function LeadsTasks({ p, lists }: { p: PersonDay; lists: NonNullable<PersonDay['lists']> }) {
  const none = lists.leads.length === 0 && lists.tasks.length === 0;
  const title = [p.sees.work && 'leads', p.sees.tasks && 'tasks'].filter(Boolean).join(' and ');
  const cut = [lists.more_leads && `the ${lists.leads.length} most urgent leads`, lists.more_tasks && `the first ${lists.tasks.length} tasks`].filter(Boolean).join(' and ');
  return (
    <Box title={title[0].toUpperCase() + title.slice(1)} note={`${[p.sees.work && 'Open leads', p.sees.tasks && 'tasks that are open or were finished this day'].filter(Boolean).join(', and ')}.${cut ? ` Showing only ${cut}.` : ''}`}>
      {none ? <Empty text="None." /> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[40rem] text-sm">
            <thead className="text-left text-xs text-slate-600"><tr><th className="px-4 py-2 font-semibold">What</th><th className="px-2 py-2 font-semibold">Type</th><th className="px-2 py-2 font-semibold">Status</th><th className="px-4 py-2 font-semibold">Last change or due</th></tr></thead>
            <tbody className="divide-y">
              {lists.leads.map((l) => (
                <tr key={`l${l.id}`}><td className="px-4 py-2">{l.name}</td><td className="px-2 py-2">Lead</td>
                  <td className="px-2 py-2"><Pill value={l.status} /> {l.sla !== 'ok' && <Pill value={l.sla} label={l.sla_label} />}</td><td className="px-4 py-2">{fmtIST(l.updated_at)}</td></tr>
              ))}
              {lists.tasks.map((t) => (
                <tr key={`t${t.id}`}><td className="px-4 py-2">{t.title}</td><td className="px-2 py-2">Task</td><td className="px-2 py-2"><Pill value={t.status} /></td>
                  <td className="px-4 py-2">{t.completed_at ? `Finished ${fmtIST(t.completed_at)}` : t.due_at ? `Due ${fmtIST(t.due_at)}` : '-'}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Box>
  );
}

function Week({ week }: { week: NonNullable<PersonDay['week']> }) {
  return (
    <Box title="Attendance, breaks and leave this week" note={`${week.total_hours} hours in all.`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[36rem] text-sm tabular-nums">
          <thead className="text-left text-xs text-slate-600"><tr><th className="px-4 py-2 font-semibold">Day</th><th className="px-2 py-2 font-semibold">In</th><th className="px-2 py-2 font-semibold">Out</th><th className="px-2 py-2 font-semibold">Break</th><th className="px-2 py-2 font-semibold">Worked</th><th className="px-4 py-2 font-semibold">Note</th></tr></thead>
          <tbody className="divide-y">
            {week.days.map((d) => (
              <tr key={d.day}><td className="px-4 py-2">{fmtDay(d.day)}</td><td className="px-2 py-2">{d.check_in ?? '-'}</td><td className="px-2 py-2">{d.check_out ?? '-'}</td>
                <td className="px-2 py-2">{d.break_minutes ? minutes(d.break_minutes) : '-'}</td><td className="px-2 py-2">{d.hours ? minutes(Math.round(d.hours * 60)) : '-'}</td><td className="px-4 py-2"><Pill value={d.state} /></td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </Box>
  );
}

function Locks({ laptop }: { laptop: NonNullable<PersonDay['laptop']> }) {
  const rows = [
    ...laptop.locks.map((l) => ({
      key: `l${l.id}`, at: l.closed_at,
      what: `Laptop locked: ${minutes(Math.round(l.working_gap_min))} of working time${l.reason ? `. Reason: ${l.reason.replace(/_/g, ' ')}${l.reason_text ? `, ${l.reason_text}` : ''}` : ''}`,
      end: l.decision ? `${DECIDED[l.decision] ?? l.decision}${l.decided_at ? ` ${time(l.decided_at)}` : ''}${l.comment ? `: ${l.comment}` : ''}` : l.reason ? 'Waiting for an answer' : 'No request sent',
    })),
    // A lock's own alerts are the lock itself, above
    ...laptop.alerts.filter((a) => !a.type.startsWith('lock.')).map((a) => ({ key: `a${a.id}`, at: a.created_at, what: ALERT_LABEL[a.type] ?? a.type, end: a.resolved_at ? `Over ${time(a.resolved_at)}` : 'Open' })),
  ].sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  return (
    <Box title="Locks, unlocks and alerts">
      {rows.length === 0 ? <Empty text="None this day." /> : (
        <ul className="divide-y text-sm">
          {rows.map((r) => <li key={r.key} className="flex flex-wrap gap-x-3 px-4 py-2"><span className="w-12 tabular-nums text-slate-600">{time(r.at)}</span><span className="flex-1">{r.what}</span><span className="text-slate-600">{r.end}</span></li>)}
        </ul>
      )}
    </Box>
  );
}
