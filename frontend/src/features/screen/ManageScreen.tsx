'use client';
// Super admin > Manage dashboard (screen.manage): what the office TV shows, who is on it, and the TVs connected.
// One Save for the settings and the people switches; connecting or switching off a TV happens at once.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { ApiFailure } from '@/shared/lib/api';
import { Button, Card, Chip, PageTitle, Switch, fmtIST } from '@/shared/ui/ui';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Loading from '@/shared/ui/Loading';
import { useToast } from '@/shared/ui/Toast';
import { manageApi, type PageKey, type ScreenPerson, type ScreenSettings, type TvDevice } from './api';

const PAGES: { key: PageKey; name: string; hint: string }[] = [
  { key: 'today', name: 'Today', hint: 'Staff, leads, tickets, website' },
  { key: 'sales', name: 'Sales', hint: 'Leads, target, funnel, sources' },
  { key: 'support', name: 'Support', hint: 'Tickets, time targets, urgency' },
];
const POPUPS: { key: keyof ScreenSettings['popups']; name: string }[] = [
  { key: 'pc_locked', name: 'Employee PC locked' },
  { key: 'p1', name: 'P1 ticket raised' },
  { key: 'site_down', name: 'Website or portal down (and back up)' },
];
const PANEL: { key: keyof ScreenSettings['panel']; name: string }[] = [
  { key: 'show', name: 'Show the panel' },
  { key: 'details', name: 'Show ticket titles (off: the number only)' },
  { key: 'breaks', name: 'Show people on a break' },
];
const TARGETS: { key: keyof ScreenSettings['targets']; name: string; hint: string; min: number; max: number }[] = [
  { key: 'leads_month', name: 'Leads per month', hint: '0 = no target line', min: 0, max: 100000 },
  { key: 'orders_month', name: 'Orders won per month', hint: '0 = no goal', min: 0, max: 100000 },
  { key: 'reply_on_time', name: 'First reply on time (%)', hint: '1 to 100', min: 1, max: 100 },
  { key: 'solved_on_time', name: 'Solved in time (%)', hint: '1 to 100', min: 1, max: 100 },
];
const SECONDS = [15, 25, 40, 60];
const POP_SECONDS = [3, 5, 8, 10];

function Row({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-wrap items-center justify-between gap-3 border-t border-portal-line py-2.5 first:border-t-0">{children}</div>;
}

/** A select of seconds; a value saved earlier that isn't in the list still shows. */
function Seconds({ id, value, options, onChange }: { id: string; value: number; options: number[]; onChange: (n: number) => void }) {
  const list = options.includes(value) ? options : [...options, value].sort((a, b) => a - b);
  return (
    <select id={id} className="input w-36" value={value} onChange={(e) => onChange(Number(e.target.value))}>
      {list.map((n) => (
        <option key={n} value={n}>{n} seconds</option>
      ))}
    </select>
  );
}

export default function ManageScreen() {
  const toast = useToast();
  const [s, setS] = useState<ScreenSettings | null>(null);
  const [saved, setSaved] = useState<string>('');
  const [people, setPeople] = useState<ScreenPerson[]>([]);
  const [shownBefore, setShownBefore] = useState<Map<number, string>>(new Map());
  const [departments, setDepartments] = useState<string[]>([]);
  const [devices, setDevices] = useState<TvDevice[]>([]);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [dept, setDept] = useState('All');
  const [search, setSearch] = useState('');
  const [code, setCode] = useState('');
  const [tvName, setTvName] = useState('');
  const [tvErr, setTvErr] = useState('');
  const [connecting, setConnecting] = useState(false);
  const [typing, setTyping] = useState<Partial<Record<keyof ScreenSettings['targets'], string>>>({}); // a target being typed

  const keyOf = (p: ScreenPerson) => `${p.show}:${p.show_work}`;

  const load = useCallback(() => {
    setLoadErr(null);
    Promise.all([manageApi.settings(), manageApi.people(), manageApi.devices()])
      .then(([st, pp, dv]) => {
        setS(st);
        setSaved(JSON.stringify(st));
        setPeople(pp.people);
        setShownBefore(new Map(pp.people.map((p) => [p.id, keyOf(p)])));
        setDepartments(pp.departments);
        setDevices(dv);
      })
      .catch(setLoadErr);
  }, []);
  useEffect(() => { load(); }, [load]);

  const changedPeople = useMemo(() => people.filter((p) => shownBefore.get(p.id) !== keyOf(p)), [people, shownBefore]);
  const dirty = !!s && (JSON.stringify(s) !== saved || changedPeople.length > 0);

  // Leaving with unsaved changes: the browser asks first
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (!s) return <Loading />;
  const set = (change: Partial<ScreenSettings>) => setS({ ...s, ...change });

  async function save() {
    if (!s || busy) return;
    if (!Object.values(s.pages).some(Boolean)) return setErr('Keep at least one page on, or the TV would be blank.');
    setBusy(true);
    setErr('');
    try {
      if (JSON.stringify(s) !== saved) {
        const st = await manageApi.saveSettings(s);
        setS(st);
        setSaved(JSON.stringify(st));
      }
      if (changedPeople.length) {
        const pp = await manageApi.savePeople(changedPeople.map((p) => ({ user_id: p.id, show: p.show, show_work: p.show_work })));
        setPeople(pp.people);
        setShownBefore(new Map(pp.people.map((p) => [p.id, keyOf(p)])));
      }
      toast('Saved. The TVs show it within a minute.');
    } catch (x) {
      setErr(x instanceof ApiFailure && x.body.code === 'settings_changed' ? 'Someone saved meanwhile. Reload the page and make your change again.' : errorText(x, 'Could not save.'));
    } finally {
      setBusy(false);
    }
  }

  /** The list again; a failure here never says the action failed (it worked). */
  async function reloadDevices() {
    try {
      setDevices(await manageApi.devices());
    } catch {
      setTvErr('Done, but the list could not be refreshed. Reload the page to see it.');
    }
  }

  async function connect() {
    if (connecting) return; // a double click must not send the code twice (the second would count as wrong)
    setConnecting(true);
    setTvErr('');
    try {
      const d = await manageApi.connect(code, tvName);
      setCode('');
      setTvName('');
      setDevices((list) => [...list.filter((x) => x.id !== d.id), d]);
      toast('Connected. The TV starts showing the screen in a few seconds.');
    } catch (x) {
      setTvErr(errorText(x, 'Could not connect the TV.'));
      setConnecting(false);
      return;
    }
    setConnecting(false);
    await reloadDevices();
  }

  async function switchOff(d: TvDevice) {
    if (!window.confirm(`Switch off "${d.name}"? It stops showing the screen at once and shows a new code.`)) return;
    setTvErr('');
    try {
      const off = await manageApi.switchOff(d.id);
      setDevices((list) => list.map((x) => (x.id === off.id ? off : x)));
    } catch (x) {
      return setTvErr(errorText(x, 'Could not switch the TV off.'));
    }
    await reloadDevices();
  }

  const q = search.trim().toLowerCase();
  const rows = people.filter((p) => (dept === 'All' || (p.department ?? 'No department') === dept) && (!q || p.name.toLowerCase().includes(q)));
  const setPerson = (id: number, change: Partial<ScreenPerson>) => setPeople(people.map((p) => (p.id === id ? { ...p, ...change } : p)));
  const setAll = (show: boolean) => setPeople(people.map((p) => (rows.some((r) => r.id === p.id) ? { ...p, show } : p)));
  const chips = ['All', ...departments, ...(people.some((p) => !p.department) ? ['No department'] : [])];
  const live = devices.filter((d) => !d.switched_off_at);

  return (
    <div className="space-y-5 pb-24">
      <PageTitle title="Manage dashboard" sub="What the office TV shows and who is on it. Saved for every TV at once.">
        <a href="/screen" target="_blank" rel="noopener" className="text-sm font-semibold text-portal-navy underline">Open the screen</a>
        <Button variant="primary" onClick={save} disabled={busy || !dirty}>{busy ? 'Saving…' : 'Save changes'}</Button>
      </PageTitle>
      {err && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">{err}</p>}

      <fieldset disabled={busy} className="contents">
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Pages on the screen" sub="They take turns on the TV. Keep at least one on.">
          {PAGES.map((p) => (
            <Row key={p.key}>
              <span><b className="text-sm">{p.name}</b> <span className="text-xs text-portal-muted">{p.hint}</span></span>
              <Switch label={`Show the ${p.name} page`} checked={s.pages[p.key]} onChange={(on) => set({ pages: { ...s.pages, [p.key]: on } })} />
            </Row>
          ))}
          <Row>
            <label htmlFor="rotate" className="text-sm">Each page stays</label>
            <Seconds id="rotate" value={s.rotate_seconds} options={SECONDS} onChange={(n) => set({ rotate_seconds: n })} />
          </Row>
        </Card>

        <Card title="Pop-up alerts on the screen" sub="Shown over the bottom of the Working on now panel.">
          {POPUPS.map((p) => (
            <Row key={p.key}>
              <span className="text-sm">{p.name}</span>
              <Switch label={p.name} checked={s.popups[p.key]} onChange={(on) => set({ popups: { ...s.popups, [p.key]: on } })} />
            </Row>
          ))}
          <Row>
            <label htmlFor="pop" className="text-sm">Each pop-up stays</label>
            <Seconds id="pop" value={s.popup_seconds} options={POP_SECONDS} onChange={(n) => set({ popup_seconds: n })} />
          </Row>
        </Card>

        <Card title="Working on now panel" sub="The TV hangs where visitors can read it: titles can be left out.">
          {PANEL.map((p) => (
            <Row key={p.key}>
              <span className="text-sm">{p.name}</span>
              <Switch label={p.name} checked={s.panel[p.key]} onChange={(on) => set({ panel: { ...s.panel, [p.key]: on } })} />
            </Row>
          ))}
        </Card>

        <Card title="Targets" sub="Shown on the Sales and Support pages.">
          {TARGETS.map((t) => (
            <Row key={t.key}>
              <label htmlFor={`t-${t.key}`} className="text-sm">{t.name} <span className="text-xs text-portal-muted">{t.hint}</span></label>
              <input
                id={`t-${t.key}`} type="number" inputMode="numeric" className="input w-32" min={t.min} max={t.max}
                value={typing[t.key] ?? String(s.targets[t.key])}
                onChange={(e) => {
                  setTyping({ ...typing, [t.key]: e.target.value });
                  const n = Number(e.target.value);
                  if (e.target.value.trim() && Number.isInteger(n) && n >= t.min && n <= t.max) set({ targets: { ...s.targets, [t.key]: n } });
                }}
                onBlur={() => setTyping({ ...typing, [t.key]: undefined })}
              />
            </Row>
          ))}
        </Card>
      </div>

      </fieldset>

      <Card title="TV devices" sub="A TV shows a 6-character code at /screen. Type it here with a name to connect it.">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">Code on the TV
            <input className="input mt-1 block w-40 font-mono uppercase tracking-widest" value={code} maxLength={8} onChange={(e) => setCode(e.target.value)} placeholder="AB3K7Q" />
          </label>
          <label className="text-sm">Name
            <input className="input mt-1 block w-60" value={tvName} maxLength={60} onChange={(e) => setTvName(e.target.value)} placeholder="Sales floor" />
          </label>
          <Button variant="primary" onClick={connect} disabled={connecting || !code.trim() || !tvName.trim()}>{connecting ? 'Connecting…' : 'Connect a TV'}</Button>
        </div>
        {tvErr && <p role="alert" className="mt-2 text-sm text-red-700">{tvErr}</p>}
        <div className="mt-4">
          {live.length === 0 && <p className="text-sm text-portal-muted">No TV connected yet.</p>}
          {live.map((d) => (
            <Row key={d.id}>
              <span className="flex items-center gap-2 text-sm">
                <b>{d.name}</b>
                {d.connected ? <Chip tone="ok">Connected</Chip> : <Chip tone="warn">Waiting for the TV</Chip>}
                <span className="text-xs text-portal-muted">{d.last_seen_at ? `Last seen ${fmtIST(d.last_seen_at)}` : 'Not seen yet'}</span>
              </span>
              <Button size="sm" onClick={() => switchOff(d)}>Switch off</Button>
            </Row>
          ))}
        </div>
      </Card>

      <fieldset disabled={busy} className="contents">
      <Card
        title="People on the screen"
        sub={`${people.filter((p) => p.show).length} shown · ${people.filter((p) => !p.show).length} hidden. New people are shown by default.`}
        action={
          <span className="flex gap-2">
            <Button size="sm" onClick={() => setAll(true)}>Show all</Button>
            <Button size="sm" onClick={() => setAll(false)}>Hide all</Button>
          </span>
        }
      >
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <input className="input w-60" type="search" aria-label="Search people" placeholder="Search a name" value={search} onChange={(e) => setSearch(e.target.value)} />
          {chips.map((c) => (
            <button key={c} type="button" aria-pressed={dept === c} onClick={() => setDept(c)}
              className={`rounded-full border px-3 py-1 text-xs font-semibold ${dept === c ? 'border-portal-navy bg-portal-navy text-white' : 'border-portal-line text-portal-text'}`}>
              {c}
            </button>
          ))}
        </div>
        {rows.length === 0 && <p className="text-sm text-portal-muted">Nobody here.</p>}
        {rows.map((p) => (
          <Row key={p.id}>
            <span className={`text-sm ${p.show ? '' : 'text-portal-muted'}`}>
              <b>{p.name}</b> <span className="text-xs text-portal-muted">{p.department ?? 'No department'}</span>
            </span>
            <span className="flex flex-wrap gap-4">
              <Switch showLabel label="Show on screen" checked={p.show} onChange={(on) => setPerson(p.id, { show: on })} />
              <Switch showLabel label="Show what they do" checked={p.show && p.show_work} disabled={!p.show}
                onChange={(on) => setPerson(p.id, { show_work: on })} />
            </span>
          </Row>
        ))}
      </Card>
      </fieldset>
    </div>
  );
}
