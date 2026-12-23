'use client';
// The leave report: requests touching the dates, or what happened to each balance in them. The Excel has the same rows and
// filters; its button shows only with attendance.download (the server checks it too).
import { useState } from 'react';
import { useMe } from '@/shared/lib/me';
import DataTable, { type Column } from '@/shared/ui/DataTable';
import LoadError from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { Button, fmtDay, Pill, Segmented, todayIST } from '@/shared/ui/ui';
import { saveFile } from '@/shared/lib/saveFile';
import { managersOf, typesOf, type People, type ReportBalance, type ReportRow } from './api';
import { useLoad } from './useLoad';

const STATUS = [['', 'All'], ['pending', 'Waiting'], ['approved', 'Approved'], ['rejected', 'Rejected'], ['cancelled', 'Cancelled']];
const part = (how: 'paid' | 'unpaid' | 'advance' | 'short') => (r: ReportRow) => r.split?.[how] ?? '—';
const REQUESTS: Column<ReportRow>[] = [
  { label: 'Name', cell: (r) => r.name }, { label: 'Department', cell: (r) => r.department || '—' }, { label: 'Manager', cell: (r) => r.manager ?? '—' },
  { label: 'Type', cell: (r) => r.type },
  { label: 'Dates', cell: (r) => (r.half ? `${fmtDay(r.start_date, true)}, ${r.half.replace('_', ' ')}` : r.start_date === r.end_date ? fmtDay(r.start_date, true) : `${fmtDay(r.start_date, true)} to ${fmtDay(r.end_date, true)}`) },
  { label: 'Status', cell: (r) => <Pill value={r.status} /> }, { label: 'Days', cell: (r) => r.days },
  { label: 'From the balance', cell: part('paid') }, { label: 'Unpaid', cell: part('unpaid') }, { label: 'Advance', cell: part('advance') }, { label: 'Not split yet', cell: part('short') },
];
const BALANCES: Column<ReportBalance>[] = [
  { label: 'Name', cell: (b) => b.name }, { label: 'Department', cell: (b) => b.department || '—' }, { label: 'Type', cell: (b) => b.type },
  { label: 'Given', cell: (b) => b.given }, { label: 'Carried on', cell: (b) => b.carried }, { label: 'Leave taken', cell: (b) => b.leave },
  { label: 'Leave waiting', cell: (b) => b.waiting }, { label: 'Taken by HR', cell: (b) => b.by_hand }, { label: 'Ended', cell: (b) => b.ended },
  { label: 'Encashed', cell: (b) => b.encashed }, { label: 'Balance today', cell: (b) => <b className={b.balance < 0 ? 'text-red-700' : ''}>{b.balance}</b> },
];

export default function LeaveReport() {
  const toast = useToast();
  const mayDownload = useMe().permissions.includes('attendance.download');
  const [f, setF] = useState(() => ({ start: `${todayIST().slice(0, 7)}-01`, end: todayIST(), user_id: '', department: '', manager_id: '', leave_type: '', status: '' }));
  const [view, setView] = useState<'requests' | 'balances'>('requests');
  const [busy, setBusy] = useState(false);
  const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
  const { data, err, load } = useLoad<{ requests: ReportRow[]; balances: ReportBalance[] }>(`/leave/report?${query}`);
  const people = useLoad<People>('/leave/people').data;

  async function download() {
    setBusy(true);
    try {
      await saveFile(`/leave/report.xlsx?${query}`, `KJS_Leave_${f.start}_${f.end}.xlsx`);
    } catch (e) {
      toast((e as Error).message, 'error');
    }
    setBusy(false);
  }
  const date = (key: 'start' | 'end', label: string) => (
    <label><span className="label">{label}</span><input type="date" className="input w-40" value={f[key]} onChange={(e) => e.target.value && setF({ ...f, [key]: e.target.value })} /></label>
  );
  const pick = (key: 'user_id' | 'department' | 'manager_id' | 'leave_type' | 'status', label: string, options: (readonly [string, string])[]) => (
    <label><span className="label">{label}</span>
      <select className="input w-auto" value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
    </label>
  );
  const all = people?.people ?? [];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        {date('start', 'From')}
        {date('end', 'To')}
        {pick('user_id', 'Employee', [['', 'Everyone'], ...all.map((p) => [String(p.id), p.name] as const)])}
        {pick('department', 'Department', [['', 'All'], ...(people?.departments ?? []).map((d) => [d, d] as const)])}
        {pick('manager_id', 'Manager', [['', 'All'], ...managersOf(all).map((p) => [String(p.id), p.name] as const)])}
        {pick('leave_type', 'Type', [['', 'All'], ...typesOf(all).map((t) => [t.code, t.name] as const)])}
        {view === 'requests' && pick('status', 'Status', STATUS.map(([v, l]) => [v, l] as const))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented label="Show" value={view} onChange={setView} options={[{ key: 'requests', label: 'Requests' }, { key: 'balances', label: 'Balances' }]} />
        {mayDownload && <Button variant="primary" disabled={busy || !data} onClick={download}>{busy ? 'Making the file…' : 'Download Excel'}</Button>}
      </div>
      <p className="text-xs text-slate-500">{view === 'requests' ? 'Days counts only the working days inside these dates.' : 'What changed inside these dates (+ added, - taken), and the balance today.'}</p>
      {err ? <LoadError error={err} onRetry={load} /> : view === 'requests'
        ? <DataTable key="requests" rows={data?.requests ?? null} columns={REQUESTS} rowKey={(r) => r.id} search={(r) => `${r.name} ${r.employee_code} ${r.department} ${r.type}`} noun="requests" empty={{ title: 'No leave in these dates' }} />
        : <DataTable key="balances" rows={data?.balances ?? null} columns={BALANCES} rowKey={(b) => `${b.user_id} ${b.type}`} search={(b) => `${b.name} ${b.employee_code} ${b.department} ${b.type}`} noun="balances" empty={{ title: 'No balances yet' }} />}
    </div>
  );
}
