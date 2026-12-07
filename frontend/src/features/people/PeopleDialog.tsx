'use client';
// The Employees window (opened from "Employees" in the attendance page's bottom bar): everyone in the hierarchy,
// the employee and department trees, who is away today, upcoming birthdays and, for people.manage, the Manage tab.
// Needs people.view (the server checks it too). Closing it goes back to the section you were on.
import { useCallback, useEffect, useState } from 'react';
import { ApiFailure } from '@/shared/lib/api';
import { useMe } from '@/shared/lib/me';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { Icon } from '@/shared/ui/icons';
import { getOverview, type Overview } from './api';
import { AWAY, counts, matches } from './hierarchy';
import BirthdayList from './BirthdayList';
import ManageTab from './ManageTab';
import OrgTree, { departmentRoots, employeeRoots } from './OrgTree';
import PeopleTable from './PeopleTable';

type Tab = 'all' | 'emp' | 'dept' | 'absent' | 'bday' | 'manage';

function todayText(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', { weekday: 'short', day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' });
}

export default function PeopleDialog({ onClose, returnTo }: { onClose: () => void; returnTo: string }) {
  const me = useMe();
  const [data, setData] = useState<Overview | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [tab, setTab] = useState<Tab>('all');
  const [q, setQ] = useState('');

  const load = useCallback(async () => {
    try {
      setData(await getOverview());
      setErr(null);
    } catch (e) {
      setErr(e);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);
  // Lost people.manage while the window was open: back to the list, never an empty tab
  const manageGone = tab === 'manage' && data !== null && !data.can_manage;
  useEffect(() => { if (manageGone) setTab('all'); }, [manageGone]);
  useEffect(() => { // Escape closes, as the other windows do
    // Not while typing in a field or a picker: there Escape closes the picker's list, not the whole window
    const onKey = (e: KeyboardEvent) => {
      const inField = e.target instanceof HTMLElement && !!e.target.closest('input, select, textarea, [role=listbox]');
      if (e.key === 'Escape' && !e.defaultPrevented && !inField) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const lost = err instanceof ApiFailure && (err.status === 403 || err.status === 404); // access or the area taken away
  const c = data ? counts(data.people) : null;
  const tabs: { id: Tab; label: string; badge?: number | string }[] = data ? [
    { id: 'all', label: 'All employees', badge: c!.total },
    { id: 'emp', label: 'Employee tree' },
    { id: 'dept', label: 'Department tree' },
    { id: 'absent', label: 'Absent today', badge: c!.away },
    { id: 'bday', label: 'Upcoming birthdays', badge: data.people.filter((p) => p.birthday_in_days !== null).length },
    ...(data.can_manage ? [{ id: 'manage' as Tab, label: 'Manage', badge: data.waiting.length ? `${data.waiting.length} new` : undefined }] : []),
  ] : [];
  const searchable = tab === 'all' || tab === 'absent' || tab === 'manage';

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 px-4 py-7" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Employees" onClick={(e) => e.stopPropagation()}
        className="flex w-full max-w-[1180px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex flex-wrap items-center gap-3.5 border-b border-slate-200 px-5 py-4">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-600"><Icon name="users" /></span>
          <div className="mr-auto flex flex-col"><h2 className="text-lg font-bold text-slate-900">Employees</h2>
            {data && <span className="text-xs text-slate-500">Today, {todayText(data.today)}</span>}</div>
          {c && (
            <div className="flex flex-wrap gap-1.5 text-xs font-semibold">
              <span className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-700"><b className="text-[13px]">{c.total}</b> employees</span>
              <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-emerald-700"><b className="text-[13px]">{c.present}</b> present</span>
              <span className="rounded-full bg-sky-50 px-2.5 py-1 text-sky-800"><b className="text-[13px]">{c.leave}</b> on leave</span>
              <span className="rounded-full bg-rose-50 px-2.5 py-1 text-rose-700"><b className="text-[13px]">{c.absent}</b> absent</span>
            </div>
          )}
          <button type="button" onClick={onClose} aria-label="Close" className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50">✕</button>
        </div>

        {data && (
          <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-200 px-5">
            <div role="tablist" className="flex flex-wrap gap-0.5">
              {tabs.map((t) => (
                <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
                  className={`-mb-px min-h-11 border-b-2 px-3.5 py-3 text-[13px] ${tab === t.id ? 'border-blue-600 font-semibold text-blue-600' : 'border-transparent font-medium text-slate-600 hover:text-slate-900'}`}>
                  {t.label}{t.badge !== undefined && <span className={`ml-1.5 rounded-full px-1.5 text-[10px] font-bold ${t.id === 'absent' ? 'bg-rose-100 text-rose-700' : t.id === 'bday' || t.id === 'manage' ? 'bg-amber-50 text-amber-800' : 'bg-slate-100 text-slate-700'}`}>{t.badge}</span>}
                </button>
              ))}
            </div>
            {searchable ? (
              <label className="my-2 flex h-9 items-center gap-2 rounded-lg border border-slate-200 px-2.5">
                <Icon name="search" className="h-3.5 w-3.5 text-slate-400" />
                <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, department" aria-label="Search employees"
                  className="w-48 border-0 text-xs outline-none" />
              </label>
            ) : <span className="py-2 text-xs text-slate-500">Click a box to see who is under it</span>}
          </div>
        )}

        <div className="max-h-[640px] min-h-[320px] overflow-y-auto bg-slate-50">
          {lost ? (
            <p className="p-10 text-center text-sm text-slate-600">You no longer have access to Employees. Ask the admin if you need it.</p>
          ) : err ? <LoadError error={err} onRetry={load} className="m-5" /> : !data ? <Loading className="p-10" /> : (
            <>
              {tab === 'all' && <PeopleTable rows={data.people.filter((p) => matches(p, q))} all={data.people} departments={data.departments} absentOnly={false} />}
              {tab === 'absent' && <PeopleTable rows={data.people.filter((p) => AWAY.includes(p.state) && matches(p, q))} all={data.people} departments={data.departments} absentOnly />}
              {tab === 'emp' && <OrgTree key="emp" roots={employeeRoots(data.people)} departments={data.departments} />}
              {tab === 'dept' && <OrgTree key="dept" roots={departmentRoots(data.people, data.departments)} departments={data.departments} />}
              {tab === 'bday' && <BirthdayList people={data.people} departments={data.departments} days={data.birthday_days} soonDays={data.birthday_soon_days} />}
              {tab === 'manage' && data.can_manage && <ManageTab data={data} query={q} myId={me.id} onChanged={load} />}
            </>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-slate-200 px-5 py-2.5 text-xs text-slate-500">
          <span>{data?.can_manage ? 'Changes save as you make them. ' : ''}Closing this window takes you back to <b className="text-slate-700">{returnTo}</b>.</span>
          <button type="button" onClick={onClose} className="btn-ghost py-1.5 text-xs">Close</button>
        </div>
      </div>
    </div>
  );
}
