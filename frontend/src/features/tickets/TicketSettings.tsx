'use client';
// Settings > Ticket settings (super admin, tickets.manage): everything on the ticket screens that can change
// without a deploy. One form, one Save: the server checks it all (and refuses to drop a value tickets still use).
import { useCallback, useEffect, useState } from 'react';
import { api, ApiFailure, type Colleague } from '@/shared/lib/api';
import { Button, PageTitle } from '@/shared/ui/ui';
import PersonPicker from '@/shared/ui/PersonPicker';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { useToast } from '@/shared/ui/Toast';
import { HIDEABLE_TABS, inUseLines, moveItem, subsFromText, type TicketSettings } from './tickets';

// Being edited: renamed words as rows, sub projects as the text typed (turned into a list on Save)
type Draft = Omit<TicketSettings, 'terms' | 'projects'> & { terms: [string, string][]; projects: { key: string; subsText: string }[] };

const toDraft = (s: TicketSettings): Draft => ({
  ...s, terms: Object.entries(s.terms), projects: s.projects.map((p) => ({ key: p.key, subsText: (p.subs ?? []).join(', ') })),
});

function Section({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border-2 border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-base font-bold text-slate-900">{title}</h2>
      {hint && <p className="mt-0.5 text-xs text-slate-500">{hint}</p>}
      <div className="mt-3 space-y-2">{children}</div>
    </section>
  );
}

/** Up, down and remove buttons for one row of a list. */
function RowTools({ onUp, onDown, onRemove, label }: { onUp: () => void; onDown: () => void; onRemove: () => void; label: string }) {
  return (
    <span className="flex shrink-0 gap-1">
      <button type="button" aria-label={`Move ${label} up`} onClick={onUp} className="rounded px-2 py-1 text-slate-500 hover:bg-slate-100">↑</button>
      <button type="button" aria-label={`Move ${label} down`} onClick={onDown} className="rounded px-2 py-1 text-slate-500 hover:bg-slate-100">↓</button>
      <button type="button" aria-label={`Remove ${label}`} onClick={onRemove} className="rounded px-2 py-1 text-red-600 hover:bg-red-50">✕</button>
    </span>
  );
}

/** People chips with a picker to add one. */
function People({ id, ids, people, onChange }: { id: string; ids: number[]; people: Colleague[]; onChange: (ids: number[]) => void }) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {ids.length === 0 && <span className="text-xs text-slate-500">Nobody picked.</span>}
        {ids.map((i) => (
          <span key={i} className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-800">
            {people.find((p) => p.id === i)?.name ?? `#${i}`}
            <button type="button" aria-label="Remove" onClick={() => onChange(ids.filter((x) => x !== i))} className="text-indigo-500 hover:text-red-700">✕</button>
          </span>
        ))}
      </div>
      <PersonPicker id={id} people={people.filter((p) => !ids.includes(p.id))} value="" emptyLabel="Add a person…"
        onChange={(v) => v && onChange([...ids, Number(v)])} />
    </div>
  );
}

export default function TicketSettingsPage() {
  const toast = useToast();
  const [d, setD] = useState<Draft | null>(null);
  const [people, setPeople] = useState<Colleague[]>([]);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<{ text: string; lines: string[] } | null>(null);

  const load = useCallback(() => {
    setLoadErr(null);
    setErr(null);
    Promise.all([api<TicketSettings>('/tickets/settings'), api<Colleague[]>('/employee/colleagues')])
      .then(([s, p]) => { setD(toDraft(s)); setPeople(p); })
      .catch(setLoadErr);
  }, []);
  useEffect(() => { load(); }, [load]);

  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (!d) return <Loading />;
  const set = (change: Partial<Draft>) => setD({ ...d, ...change });

  async function save() {
    if (!d || busy) return;
    setBusy(true);
    setErr(null);
    const terms = Object.fromEntries(d.terms.filter(([k, v]) => k.trim() && v.trim()));
    try {
      const projects = d.projects.map((p) => ({ key: p.key, subs: subsFromText(p.subsText) }));
      const s = await api<TicketSettings>('/tickets/settings', { method: 'PUT', body: { ...d, terms, projects } });
      setD(toDraft(s));
      toast('Ticket settings saved. Every ticket screen uses them now.');
    } catch (x) {
      const body = x instanceof ApiFailure ? x.body : null;
      setErr({ text: errorText(x, 'Could not save.'), lines: body?.code === 'in_use' ? inUseLines(body.details) : [] });
    } finally {
      setBusy(false);
    }
  }

  const input = 'input';
  const small = 'input w-24';
  return (
    <div className="space-y-5 pb-24">
      <PageTitle title="Ticket settings" sub="Words, lists, SLA hours and rules for Tasks & Track. Saved for everyone at once." />

      <Section title="Rename words" hint="Any word on the ticket screens: a label, a tab, a column or a list item. Renaming a list item here keeps the tickets that use it.">
        {d.terms.map(([k, v], i) => (
          <div key={i} className="flex flex-wrap items-center gap-2">
            <input className={input} aria-label="Shown word" placeholder="Shown word, e.g. Severity" value={k} maxLength={60}
              onChange={(e) => set({ terms: d.terms.map((t, j) => (j === i ? [e.target.value, t[1]] : t)) })} />
            <span className="text-slate-400">→</span>
            <input className={input} aria-label="New word" placeholder="New word, e.g. Priority" value={v} maxLength={60}
              onChange={(e) => set({ terms: d.terms.map((t, j) => (j === i ? [t[0], e.target.value] : t)) })} />
            <button type="button" aria-label="Remove" onClick={() => set({ terms: d.terms.filter((_, j) => j !== i) })} className="rounded px-2 py-1 text-red-600 hover:bg-red-50">✕</button>
          </div>
        ))}
        <Button size="sm" onClick={() => set({ terms: [...d.terms, ['', '']] })}>+ Rename a word</Button>
      </Section>

      <Section title="Statuses" hint="The first one is what a new ticket gets; moving a ticket out of it counts as responded. Finished = the SLA clock stops and the ticket leaves the open counts. Pauses SLA = the resolution clock is paused while a ticket is in it (e.g. On hold). A status tickets use can't be removed or change Finished or Pauses SLA.">
        {d.statuses.map((s, i) => (
          <div key={i} className="flex flex-wrap items-center gap-3">
            <input className={input} aria-label="Status name" value={s.key} maxLength={60}
              onChange={(e) => set({ statuses: d.statuses.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)) })} />
            <label className="flex items-center gap-1 text-sm">
              <input type="checkbox" checked={!!s.done} onChange={(e) => set({ statuses: d.statuses.map((x, j) => (j === i ? { ...x, done: e.target.checked } : x)) })} />
              Finished
            </label>
            <label className="flex items-center gap-1 text-sm">
              <input type="checkbox" checked={!!s.pause} onChange={(e) => set({ statuses: d.statuses.map((x, j) => (j === i ? { ...x, pause: e.target.checked } : x)) })} />
              Pauses SLA
            </label>
            <RowTools label={s.key} onUp={() => set({ statuses: moveItem(d.statuses, i, -1) })} onDown={() => set({ statuses: moveItem(d.statuses, i, 1) })}
              onRemove={() => set({ statuses: d.statuses.filter((_, j) => j !== i) })} />
          </div>
        ))}
        <Button size="sm" onClick={() => set({ statuses: [...d.statuses, { key: '', done: false }] })}>+ Add a status</Button>
      </Section>

      <Section title="Severities and SLA hours" hint="Hours count every hour, nights and Sundays too. Leave hours empty for no SLA. P1 = opening one alerts the admins at once and it is auto-assigned at night too.">
        {d.severities.map((s, i) => (
          <div key={i} className="flex flex-wrap items-center gap-3">
            <input className={input} aria-label="Severity name" value={s.key} maxLength={60}
              onChange={(e) => set({ severities: d.severities.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)) })} />
            <label className="flex items-center gap-1 text-sm">Respond in
              <input className={small} type="number" min={0.1} step="any" aria-label={`${s.key} respond hours`} value={s.respond_hours ?? ''}
                onChange={(e) => set({ severities: d.severities.map((x, j) => (j === i ? { ...x, respond_hours: e.target.value === '' ? null : Number(e.target.value) } : x)) })} /> h
            </label>
            <label className="flex items-center gap-1 text-sm">Resolve in
              <input className={small} type="number" min={0.1} step="any" aria-label={`${s.key} resolve hours`} value={s.resolve_hours ?? ''}
                onChange={(e) => set({ severities: d.severities.map((x, j) => (j === i ? { ...x, resolve_hours: e.target.value === '' ? null : Number(e.target.value) } : x)) })} /> h
            </label>
            <label className="flex items-center gap-1 text-sm font-semibold text-red-700">
              <input type="checkbox" checked={!!s.p1} onChange={(e) => set({ severities: d.severities.map((x, j) => (j === i ? { ...x, p1: e.target.checked } : x)) })} />
              P1
            </label>
            <RowTools label={s.key} onUp={() => set({ severities: moveItem(d.severities, i, -1) })} onDown={() => set({ severities: moveItem(d.severities, i, 1) })}
              onRemove={() => set({ severities: d.severities.filter((_, j) => j !== i) })} />
          </div>
        ))}
        <Button size="sm" onClick={() => set({ severities: [...d.severities, { key: '', respond_hours: null, resolve_hours: null, p1: false }] })}>+ Add a severity</Button>
      </Section>

      <Section title="Types">
        {d.types.map((t, i) => (
          <div key={i} className="flex items-center gap-3">
            <input className={input} aria-label="Type name" value={t.key} maxLength={60}
              onChange={(e) => set({ types: d.types.map((x, j) => (j === i ? { key: e.target.value } : x)) })} />
            <RowTools label={t.key} onUp={() => set({ types: moveItem(d.types, i, -1) })} onDown={() => set({ types: moveItem(d.types, i, 1) })}
              onRemove={() => set({ types: d.types.filter((_, j) => j !== i) })} />
          </div>
        ))}
        <Button size="sm" onClick={() => set({ types: [...d.types, { key: '' }] })}>+ Add a type</Button>
      </Section>

      <Section title="Projects and sub projects" hint="Sub projects: separated by commas.">
        {d.projects.map((p, i) => (
          <div key={i} className="flex flex-wrap items-center gap-3">
            <input className={input} aria-label="Project name" value={p.key} maxLength={60}
              onChange={(e) => set({ projects: d.projects.map((x, j) => (j === i ? { ...x, key: e.target.value } : x)) })} />
            <input className="input min-w-[16rem] flex-1" aria-label={`${p.key} sub projects`} placeholder="Leads, Attendance, Chat"
              value={p.subsText}
              onChange={(e) => set({ projects: d.projects.map((x, j) => (j === i ? { ...x, subsText: e.target.value } : x)) })} />
            <RowTools label={p.key} onUp={() => set({ projects: moveItem(d.projects, i, -1) })} onDown={() => set({ projects: moveItem(d.projects, i, 1) })}
              onRemove={() => set({ projects: d.projects.filter((_, j) => j !== i) })} />
          </div>
        ))}
        <Button size="sm" onClick={() => set({ projects: [...d.projects, { key: '', subsText: '' }] })}>+ Add a project</Button>
      </Section>

      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Ticket number" hint="Shown before every number, e.g. KJS-12. Up to 12 letters, digits, - or _; starts with a letter and does not end with a digit.">
          <input className={input} aria-label="Number prefix" value={d.prefix} maxLength={12} onChange={(e) => set({ prefix: e.target.value })} />
        </Section>

        <Section title="Tabs on a ticket" hint="Tick a tab to hide it. Details always shows.">
          <div className="flex flex-wrap gap-4">
            {HIDEABLE_TABS.map((t) => (
              <label key={t} className="flex items-center gap-1 text-sm">
                <input type="checkbox" checked={d.hidden_tabs.includes(t)}
                  onChange={(e) => set({ hidden_tabs: e.target.checked ? [...d.hidden_tabs, t] : d.hidden_tabs.filter((x) => x !== t) })} />
                Hide {t}
              </label>
            ))}
          </div>
        </Section>

        <Section title="Auto-assign" hint="A ticket nobody took goes to the person with the fewest open tickets. At night, on Sundays and holidays only P1.">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={d.auto_assign.enabled} onChange={(e) => set({ auto_assign: { ...d.auto_assign, enabled: e.target.checked } })} />
            On
          </label>
          <label className="flex items-center gap-2 text-sm">After
            <input className={small} type="number" min={1} max={10080} step={1} aria-label="Minutes before auto-assign" value={d.auto_assign.after_minutes}
              onChange={(e) => set({ auto_assign: { ...d.auto_assign, after_minutes: Math.trunc(Number(e.target.value)) } })} /> minutes unassigned
          </label>
        </Section>

        <Section title="P1 alert" hint="Every admin and the super admin always get it. Add anyone else who must hear at once.">
          <People id="p1-people" ids={d.p1_alert_user_ids} people={people} onChange={(ids) => set({ p1_alert_user_ids: ids })} />
        </Section>
      </div>

      <Section title="Report a problem" hint="'Report a problem' in the header raises a ticket with these values. These people are added as members, with no assignee: one of them takes it.">
        <div className="flex flex-wrap gap-3">
          {([['kind', 'Type', d.types], ['project', 'Project', d.projects], ['severity', 'Severity', d.severities]] as const).map(([f, label, list]) => (
            <label key={f} className="text-sm">
              <span className="label">{label}</span>
              <select className="input" value={d.report[f]} onChange={(e) => set({ report: { ...d.report, [f]: e.target.value } })}>
                {!list.some((x) => x.key === d.report[f]) && <option value={d.report[f]}>{d.report[f]} (not in the list)</option>}
                {list.filter((x) => x.key.trim()).map((x) => <option key={x.key} value={x.key}>{x.key}</option>)}
              </select>
            </label>
          ))}
        </div>
        <People id="report-people" ids={d.report.assignee_ids} people={people} onChange={(ids) => set({ report: { ...d.report, assignee_ids: ids } })} />
      </Section>

      <div className="fixed inset-x-0 bottom-0 z-20 border-t-2 border-slate-200 bg-white/95 px-6 py-3 shadow-[0_-4px_12px_rgba(0,0,0,0.06)]">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center gap-3">
          {err && (
            <div role="alert" className="flex-1 text-sm text-red-700">
              {err.text}
              {err.lines.map((l) => <div key={l} className="font-medium">{l}</div>)}
            </div>
          )}
          <span className="ml-auto" />
          <Button onClick={load} disabled={busy}>Undo changes</Button>
          <Button variant="primary" onClick={save} disabled={busy}>{busy ? 'Saving…' : 'Save settings'}</Button>
        </div>
      </div>
    </div>
  );
}
