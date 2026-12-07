'use client';
// Manage (people.manage): place new joiners, change anyone's department or manager, tick who may open this window,
// remove someone (their people move up to their manager) and restore them. Every change saves at once; the
// server checks every rule again (never yourself, only people below you, no reporting loops).
import { useState } from 'react';
import PersonPicker from '@/shared/ui/PersonPicker';
import { ApiFailure } from '@/shared/lib/api';
import { useToast } from '@/shared/ui/Toast';
import Spinner from '@/shared/ui/Spinner';
import { type Brief, type Overview, place, removePerson, restorePerson, setAccess } from './api';
import { below, matches } from './hierarchy';
import { Avatar, tone } from './parts';

function failText(e: unknown): string {
  return e instanceof ApiFailure ? e.message : 'Could not save. Please try again.';
}

function DeptSelect({ value, departments, onChange, label, disabled }: {
  value: string; departments: string[]; onChange: (v: string) => void; label: string; disabled?: boolean;
}) {
  return (
    <select aria-label={label} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}
      className="input max-w-[170px] py-1.5 text-xs">
      <option value="">Choose…</option>
      {departments.map((d) => <option key={d} value={d}>{d}</option>)}
    </select>
  );
}

export default function ManageTab({ data, query, myId, onChanged }: {
  data: Overview; query: string; myId: number; onChanged: () => Promise<void>;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState<number | null>(null); // the person being saved
  const [asking, setAsking] = useState<number | null>(null); // "Remove X?" shown for this person
  const [pending, setPending] = useState<Record<number, { dept: string; mgr: string }>>({}); // new joiners, not saved yet

  const placed = data.people;
  const managerChoices = (self: number) => {
    const no = below(placed, self).add(self);
    return placed.filter((p) => !no.has(p.id)).map((p) => ({ id: p.id, name: p.name, employee_code: p.department ?? 'Management' }));
  };

  async function save(id: number, work: () => Promise<unknown>, done: string) {
    setBusy(id);
    try {
      await work();
      await onChanged();
      toast(done);
    } catch (e) {
      toast(failText(e));
    } finally {
      setBusy(null);
    }
  }

  const shown = placed.filter((p) => matches(p, query));
  const waiting = data.waiting.filter((p) => matches(p, query));

  return (
    <div className="flex flex-col gap-5 p-5">
      <div className="flex items-start gap-3 rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-[13px] text-slate-700">
        <b className="shrink-0">You can change the hierarchy.</b>
        <span>Put each employee in a department and under a manager; the trees update at once. Tick who may open this window, and remove anyone who has left.</span>
      </div>

      {waiting.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wide text-amber-800">Waiting to be placed · {waiting.length}</h3>
          {waiting.map((u: Brief) => {
            const pd = pending[u.id] ?? { dept: u.department ?? '', mgr: '' };
            const ok = !!pd.dept && !!pd.mgr;
            const setP = (ch: Partial<typeof pd>) => setPending((x) => ({ ...x, [u.id]: { ...pd, ...ch } }));
            return (
              <div key={u.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2.5">
                <Avatar name={u.name} toneClass={tone(pd.dept || null, data.departments)} />
                <div className="mr-auto flex min-w-[140px] flex-col"><span className="text-[13px] font-semibold">{u.name}</span><span className="text-[11px] text-slate-600">{u.job_title || 'No job title'}</span></div>
                <label className="flex items-center gap-1.5 text-xs text-slate-600">Department
                  <DeptSelect label={`Department of ${u.name}`} value={pd.dept} departments={data.departments} onChange={(v) => setP({ dept: v })} />
                </label>
                <div className="flex items-center gap-1.5 text-xs text-slate-600">
                  <label htmlFor={`mgr-${u.id}`}>Reports to</label>
                  <div className="w-52"><PersonPicker id={`mgr-${u.id}`} people={managerChoices(u.id)} value={pd.mgr} onChange={(v) => setP({ mgr: v })} emptyLabel="Choose…" /></div>
                </div>
                <button type="button" disabled={!ok || busy !== null}
                  onClick={() => save(u.id, () => place(u.id, { department: pd.dept, manager_id: Number(pd.mgr) }), `${u.name} is placed.`)}
                  className="btn-dark py-1.5 text-xs">{busy === u.id && <Spinner />}Add to hierarchy</button>
              </div>
            );
          })}
        </section>
      )}

      <section className="flex flex-col gap-2">
        <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">In the hierarchy · {placed.length}</h3>
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
          <table className="w-full min-w-[860px] border-collapse text-sm">
            <thead>
              <tr className="bg-slate-50 text-left text-[11px] uppercase tracking-wide text-slate-600">
                <th className="border-b border-slate-200 px-4 py-2.5">Employee</th>
                <th className="border-b border-slate-200 px-4 py-2.5">Department</th>
                <th className="border-b border-slate-200 px-4 py-2.5">Reports to</th>
                <th className="border-b border-slate-200 px-4 py-2.5">Can open Employees</th>
                <th className="border-b border-slate-200 px-4 py-2.5 text-right">{data.can_remove ? 'Remove' : ''}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((p) => {
                const locked = p.top || p.id === myId; // the top of the tree, and yourself (the server refuses both)
                return (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="border-b border-slate-100 px-4 py-2">
                      <div className="flex items-center gap-2.5"><Avatar name={p.name} toneClass={tone(p.department, data.departments)} />
                        <div className="flex flex-col"><span className="font-semibold">{p.name}{p.id === myId && <span className="ml-1 text-[11px] font-normal text-slate-500">(you)</span>}</span><span className="text-[11px] text-slate-500">{p.job_title}</span></div></div>
                    </td>
                    <td className="border-b border-slate-100 px-4 py-2">
                      {p.top ? <span className="text-xs text-slate-500">Management</span> : (
                        <DeptSelect label={`Department of ${p.name}`} value={p.department ?? ''} departments={data.departments} disabled={locked || busy !== null}
                          onChange={(v) => v && save(p.id, () => place(p.id, { department: v }), `${p.name} moved to ${v}.`)} />
                      )}
                    </td>
                    <td className="border-b border-slate-100 px-4 py-2">
                      {p.top ? <span className="text-xs text-slate-500">Top of the tree</span> : locked ? <span className="text-xs text-slate-500">—</span> : (
                        <div className="w-52"><PersonPicker id={`boss-${p.id}`} people={managerChoices(p.id)} value={p.manager_id ? String(p.manager_id) : ''}
                          onChange={(v) => v && save(p.id, () => place(p.id, { manager_id: Number(v) }), `${p.name}'s manager changed.`)} emptyLabel="Choose…" /></div>
                      )}
                    </td>
                    <td className="border-b border-slate-100 px-4 py-2">
                      <label className="inline-flex min-h-8 cursor-pointer items-center gap-2 text-xs">
                        <input type="checkbox" checked={!!p.can_open} disabled={locked || !!p.access_locked || busy !== null} className="h-4 w-4 accent-blue-600"
                          onChange={() => save(p.id, () => setAccess(p.id, !p.can_open), p.can_open ? `${p.name} can no longer open Employees.` : `${p.name} can open Employees.`)} />
                        <span className={`font-semibold ${p.can_open ? 'text-emerald-700' : 'text-slate-500'}`}>{p.access_locked === 'role' ? 'Allowed by their role' : p.access_locked === 'manage' ? 'Allowed (can manage)' : p.can_open ? 'Allowed' : 'No access'}</span>
                      </label>
                    </td>
                    <td className="border-b border-slate-100 px-4 py-2 text-right">
                      {locked || !data.can_remove ? null : asking === p.id ? (
                        <span className="inline-flex flex-wrap items-center justify-end gap-1.5 text-xs text-slate-600">
                          Remove {p.name}? Their account is switched off; the people under them move up.
                          <button type="button" disabled={busy !== null} className="rounded-md bg-rose-600 px-2.5 py-1.5 font-semibold text-white"
                            onClick={() => { setAsking(null); save(p.id, () => removePerson(p.id), `${p.name} is removed.`); }}>Yes, remove</button>
                          <button type="button" className="btn-ghost px-2.5 py-1 text-xs" onClick={() => setAsking(null)}>Cancel</button>
                        </span>
                      ) : (
                        <button type="button" disabled={busy !== null} onClick={() => setAsking(p.id)} aria-label={`Remove ${p.name}`}
                          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50">Remove</button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {data.removed.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">Removed · {data.removed.length}</h3>
          {data.removed.map((x) => (
            <div key={x.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-slate-300 bg-white px-3.5 py-2">
              <Avatar name={x.name} toneClass={tone(x.department, data.departments)} />
              <div className="mr-auto flex flex-col"><span className="text-[13px] font-semibold text-slate-500 line-through">{x.name}</span><span className="text-[11px] text-slate-500">{x.job_title}</span></div>
              {data.can_restore ? (
                <button type="button" disabled={busy !== null} onClick={() => save(x.id, () => restorePerson(x.id), `${x.name} is back.`)}
                  className="btn-ghost py-1.5 text-xs">{busy === x.id && <Spinner />}Restore</button>
              ) : <span className="text-[11px] text-slate-500">Only an admin can restore</span>}
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
