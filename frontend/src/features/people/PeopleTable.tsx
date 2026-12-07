'use client';
// All employees / Absent today: one row per person (department, manager, check-in or reason, status).
import type { PersonRow } from './api';
import { STATE_LABEL } from './hierarchy';
import { Avatar, DeptChip, StatePill, tone } from './parts';

export default function PeopleTable({ rows, all, departments, absentOnly }: {
  rows: PersonRow[]; all: PersonRow[]; departments: string[]; absentOnly: boolean;
}) {
  const name = new Map(all.map((p) => [p.id, p.name]));
  if (!rows.length) {
    return <p className="p-8 text-center text-sm text-slate-500">{absentOnly ? 'Nobody is away today.' : 'No one matches.'}</p>;
  }
  return (
    <div className="overflow-x-auto bg-white">
      <table className="w-full min-w-[640px] border-collapse text-sm">
        <thead>
          <tr className="bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-600">
            <th className="border-b border-slate-200 px-4 py-2.5">Employee</th>
            <th className="border-b border-slate-200 px-4 py-2.5">Department</th>
            <th className="border-b border-slate-200 px-4 py-2.5">Reports to</th>
            <th className="border-b border-slate-200 px-4 py-2.5">{absentOnly ? 'Reason' : 'Checked in'}</th>
            <th className="border-b border-slate-200 px-4 py-2.5">Status</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.id} className="hover:bg-slate-50">
              <td className="border-b border-slate-100 px-4 py-2">
                <div className="flex items-center gap-2.5">
                  <Avatar name={p.name} toneClass={tone(p.department, departments)} />
                  <div className="flex flex-col"><span className="font-semibold text-slate-900">{p.name}</span><span className="text-[11px] text-slate-500">{p.job_title}</span></div>
                </div>
              </td>
              <td className="border-b border-slate-100 px-4 py-2"><DeptChip name={p.department} toneClass={tone(p.department, departments)} /></td>
              <td className="border-b border-slate-100 px-4 py-2 text-slate-600">{p.manager_id ? name.get(p.manager_id) ?? '—' : '—'}</td>
              <td className="border-b border-slate-100 px-4 py-2 font-mono text-xs text-slate-600">
                {absentOnly ? (p.state === 'absent' ? 'Not checked in' : STATE_LABEL[p.state]) : (p.check_in ?? '--')}
              </td>
              <td className="border-b border-slate-100 px-4 py-2"><StatePill state={p.state} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
