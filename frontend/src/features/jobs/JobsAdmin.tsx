'use client';
// Settings > Background jobs (jobs.manage): every job with its on/off switch, Run now, how its last run went, and
// the settings that tune it (changed here beat the ini file; a server env value beats both). The server checks
// every rule again (ranges, rules between keys, env-locked keys, a broken file); its message is shown as it is.
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, ApiFailure } from '@/shared/lib/api';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { Button, Card, Chip, fmtIST, Switch } from '@/shared/ui/ui';
import { useToast } from '@/shared/ui/Toast';
import type { Job, JobSetting, JobsPage } from './api';
import { jobTitle, rangeText, resultText, settingLabel } from './jobs';

const fail = (e: unknown, fallback: string) => (e instanceof ApiFailure ? e.message : fallback);
const STATUS: Record<string, { tone: 'ok' | 'warn' | 'bad' | 'plain'; label: string }> = {
  ok: { tone: 'ok', label: 'Last run ok' },
  failed: { tone: 'bad', label: 'Last run failed' },
  timeout: { tone: 'bad', label: 'Last run took too long' },
  cancelled: { tone: 'warn', label: 'Last run stopped (restart)' },
  skipped: { tone: 'warn', label: 'Run now skipped: already running' },
  '': { tone: 'plain', label: 'Not run yet' },
};
const SOURCE: Record<JobSetting['source'], string> = {
  env: 'Server setting', portal: 'Changed here', ini: 'From the file', default: 'Default',
};

export default function JobsAdmin() {
  const [page, setPage] = useState<{ data: JobsPage; read: number } | null>(null);
  const reads = useRef(0); // reads started so far: each page remembers which read brought it
  const [err, setErr] = useState<unknown>(null);
  const toast = useToast();
  // One read at a time: a refresh asked for meanwhile runs once right after (so it sees the latest change), and an
  // answer is never thrown away for a newer request (a slow server still updates the page)
  const busy = useRef(false);
  const again = useRef(false);
  const shown = useRef(false);
  const warned = useRef(false); // a failed refresh is said once, until one works again (Run now polls every 3 s)
  const load = useCallback(async (): Promise<void> => {
    if (busy.current) { again.current = true; return; }
    busy.current = true;
    if (!shown.current) setErr(null);
    do {
      again.current = false;
      try {
        const n = ++reads.current;
        const p = await api<JobsPage>('/admin/jobs');
        shown.current = true;
        warned.current = false;
        setPage({ data: p, read: n });
      } catch (e) {
        // The page is already there: keep it (and anything typed), just say the refresh failed
        if (!shown.current) setErr(e);
        else if (!warned.current) { warned.current = true; toast(fail(e, 'Could not refresh the jobs.'), 'error'); }
      }
    } while (again.current);
    busy.current = false;
  }, [toast]);
  useEffect(() => { load(); }, [load]);
  if (err) return <LoadError error={err} onRetry={load} />;
  if (!page) return <Loading />;
  const data = page.data;
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center gap-3 text-sm text-portal-text">
          {data.jobs_enabled
            ? <Chip tone="ok">Background jobs are on</Chip>
            : <Chip tone="bad">All background jobs are off (app.ini jobs_enabled)</Chip>}
          <span>Job hours {data.jobs_hours}, Monday to Saturday{data.in_job_hours ? ' (now inside them)' : ' (now outside them)'}.</span>
          <span>Each job is checked every {data.interval_seconds} seconds.</span>
        </div>
      </Card>
      {data.jobs.map((j) => (
        <JobCard key={j.name} job={j} read={page.read} readsStarted={() => reads.current}
          masterOn={data.jobs_enabled} waitSeconds={data.job_timeout_seconds + 30} onChanged={load} />
      ))}
    </div>
  );
}

function JobCard({ job, read, readsStarted, masterOn, waitSeconds, onChanged }: {
  job: Job; read: number; readsStarted: () => number; masterOn: boolean; waitSeconds: number; onChanged: () => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  // Run now clicked: wait until an answer from a read started AFTER the server took the click says the run it
  // started has ended (manual_running false). `after` = reads started when the click was accepted (an answer already
  // on its way can't end the wait); `at` = this browser's clock, only to stop after the server's job time limit.
  const [waiting, setWaiting] = useState<{ at: number; after: number } | null>(null);
  const st = STATUS[job.last_status] ?? STATUS[''];
  const areaOff = job.area_level === 'off';
  const running = waiting !== null && (read <= waiting.after || job.manual_running);
  useEffect(() => {
    if (waiting !== null && read > waiting.after && !job.manual_running) setWaiting(null); // ended: result shown
  }, [read, job.manual_running, waiting]);
  useEffect(() => {
    if (waiting === null) return;
    const timer = setInterval(() => {
      if (Date.now() - waiting.at > waitSeconds * 1000) {
        setWaiting(null);
        toast(`${jobTitle(job.name)} is still running. Check back later.`);
      } else onChanged();
    }, 3000);
    return () => clearInterval(timer);
  }, [waiting, onChanged, waitSeconds, toast, job.name]);

  const switchIt = (on: boolean) => {
    setBusy(true);
    api(`/admin/jobs/${job.name}`, { method: 'PUT', body: { enabled: on } })
      .then(() => { toast(on ? `${jobTitle(job.name)} switched on.` : `${jobTitle(job.name)} switched off.`); onChanged(); })
      .catch((e) => toast(fail(e, 'Could not switch it.'), 'error'))
      .finally(() => setBusy(false));
  };
  const runNow = () => {
    setBusy(true);
    api(`/admin/jobs/${job.name}/run`, { method: 'POST' })
      .then(() => { toast(`${jobTitle(job.name)} started. Its result shows here when it finishes.`); setWaiting({ at: Date.now(), after: readsStarted() }); onChanged(); })
      .catch((e) => toast(fail(e, 'Could not start it.'), 'error'))
      .finally(() => setBusy(false));
  };

  return (
    <Card
      title={jobTitle(job.name)}
      sub={job.about || undefined}
      action={<Switch checked={job.enabled} onChange={switchIt} label={`${jobTitle(job.name)} on`} disabled={busy} />}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {!job.enabled && <Chip tone="bad">Switched off here</Chip>}
        {areaOff && <Chip tone="bad">Its area ({job.area}) is off</Chip>}
        {job.any_time && <Chip tone="info">Runs day and night</Chip>}
        {running ? <Chip tone="info">Running now…</Chip> : <Chip tone={st.tone}>{st.label}</Chip>}
        {job.last_finished_at && (
          <span className="text-portal-muted">
            {fmtIST(job.last_finished_at)}{job.last_manual ? ' (Run now)' : ''}
          </span>
        )}
      </div>
      {job.last_status === 'ok' && resultText(job.last_result) && (
        <p className="mt-2 text-[13px] text-portal-text">{resultText(job.last_result)}</p>
      )}
      {job.last_error && job.last_status !== 'ok' && (
        <p className="mt-2 text-[13px] text-red-700">{job.last_error}</p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={runNow} disabled={busy || !masterOn || !job.enabled || areaOff}>Run now</Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          {open ? 'Hide settings' : 'Settings'}
        </Button>
        {job.name === 'auto_assign' && (
          <Link href="/admin/auto-assign" className="text-[13px] font-semibold text-portal-gold-text hover:underline">
            Who gets batches: Auto-assign page
          </Link>
        )}
      </div>
      {open && <JobSettings name={job.name} />}
    </Card>
  );
}

function JobSettings({ name }: { name: string }) {
  const [rows, setRows] = useState<JobSetting[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const load = useCallback(() => {
    setErr(null);
    return api<JobSetting[]>(`/admin/jobs/${name}/settings`).then(setRows).catch(setErr);
  }, [name]);
  useEffect(() => { load(); }, [load]);
  if (err) return <div className="mt-3"><LoadError error={err} onRetry={load} /></div>;
  if (!rows) return <div className="mt-3"><Loading /></div>;
  if (rows.length === 0) return <p className="mt-3 text-[13px] text-portal-muted">Nothing to set for this job here.</p>;
  return (
    <div className="mt-3 divide-y divide-portal-line-soft rounded-xl border border-portal-line">
      {rows.map((r) => <SettingRow key={r.setting} job={name} row={r} onSaved={setRows} />)}
    </div>
  );
}

function SettingRow({ job, row, onSaved }: { job: string; row: JobSetting; onSaved: (rows: JobSetting[]) => void }) {
  const toast = useToast();
  const [value, setValue] = useState(String(row.value ?? ''));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const changed = value.trim() !== String(row.value ?? '');
  const save = () => {
    setBusy(true); setMsg('');
    api<JobSetting[]>(`/admin/jobs/${job}/settings/${row.setting}`, { method: 'PUT', body: { value: value.trim() } })
      .then((rows) => { onSaved(rows); toast(`${settingLabel(row.setting)} saved.`); })
      .catch((e) => setMsg(fail(e, 'Could not save it.')))
      .finally(() => setBusy(false));
  };
  const reset = () => {
    setBusy(true); setMsg('');
    api<JobSetting[]>(`/admin/jobs/${job}/settings/${row.setting}`, { method: 'DELETE' })
      .then((rows) => {
        onSaved(rows);
        setValue(String(rows.find((x) => x.setting === row.setting)?.value ?? ''));
        toast(`${settingLabel(row.setting)} is back to the file's value.`);
      })
      .catch((e) => setMsg(fail(e, 'Could not reset it.')))
      .finally(() => setBusy(false));
  };
  const range = rangeText(row);
  return (
    <div className="flex flex-wrap items-start gap-3 p-3">
      <div className="min-w-[12rem] flex-1">
        <p className="text-sm font-semibold text-portal-ink">{settingLabel(row.setting)}</p>
        <p className="font-mono text-[11px] text-portal-muted">{row.file} · {row.setting.split('.')[1]}</p>
        <p className="text-[12px] text-portal-muted">
          {SOURCE[row.source] ?? row.source}{range ? ` · allowed: ${range}` : ''}{row.default !== null && row.default !== undefined ? ` · default ${String(row.default)}` : ''}
        </p>
        {row.note && <p className="text-[12px] text-amber-700">{row.note}</p>}
        {row.portal_value !== null && row.source !== 'portal' && (
          <p className="text-[12px] text-amber-700">Saved here but not in use: {row.portal_value}. Reset removes it.</p>
        )}
        {msg && <p role="alert" className="text-[12px] text-red-700">{msg}</p>}
      </div>
      <div className="flex items-center gap-2">
        <input className="input w-28" value={value} onChange={(e) => setValue(e.target.value)}
          disabled={busy || row.locked_by_env} aria-label={settingLabel(row.setting)} />
        <Button size="sm" variant="primary" onClick={save} disabled={busy || row.locked_by_env || !changed || !value.trim()}>Save</Button>
        {row.portal_value !== null && <Button size="sm" variant="ghost" onClick={reset} disabled={busy}>Reset</Button>}
      </div>
      {row.locked_by_env && <p className="w-full text-[12px] text-portal-muted">Set by the server&apos;s environment: change it there.</p>}
    </div>
  );
}
