'use client';
// Upcoming birthdays: today's first (bigger), then the next days. Only the day and month are known here.
import type { PersonRow } from './api';
import { monthDay, upcoming, whenText } from './hierarchy';
import { Avatar, tone } from './parts';

export default function BirthdayList({ people, departments, days, soonDays }: {
  people: PersonRow[]; departments: string[]; days: number; soonDays: number;
}) {
  const list = upcoming(people);
  const today = list.filter((p) => p.birthday_in_days === 0);
  const later = list.filter((p) => p.birthday_in_days! > 0);
  if (!list.length) return <p className="p-8 text-center text-sm text-slate-500">No birthdays in the next {days} days.</p>;
  return (
    <div className="flex flex-col gap-4 p-5">
      {today.map((p) => (
        <div key={p.id} className="flex flex-wrap items-center gap-4 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3.5">
          <Avatar name={p.name} toneClass={tone(p.department, departments)} size="h-12 w-12 text-base" />
          <div className="flex flex-col">
            <span className="text-[11px] font-bold uppercase tracking-wider text-amber-800">Birthday today</span>
            <span className="text-lg font-bold text-slate-900">{p.name}</span>
            <span className="text-xs text-slate-600">{[p.department, p.job_title].filter(Boolean).join(' · ')}</span>
          </div>
        </div>
      ))}
      {later.length > 0 && <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Next {days} days</h3>}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(250px,1fr))] gap-2.5">
        {later.map((p) => {
          const { mon, day } = monthDay(p.birthday!);
          const soon = p.birthday_in_days! <= soonDays; // people.ini birthday_soon_days
          return (
            <div key={p.id} className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-3">
              <div className="flex h-12 w-12 shrink-0 flex-col overflow-hidden rounded-lg border border-slate-200 text-center">
                <span className="bg-rose-500 py-0.5 text-[9px] font-bold uppercase text-white">{mon}</span>
                <span className="pt-1 text-lg font-bold leading-none text-slate-900">{day}</span>
              </div>
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-[13px] font-semibold text-slate-900">{p.name}</span>
                <span className="truncate text-[11px] text-slate-500">{[p.department, p.job_title].filter(Boolean).join(' · ')}</span>
              </div>
              <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${soon ? 'bg-amber-50 text-amber-800' : 'bg-slate-100 text-slate-700'}`}>
                {whenText(p.birthday_in_days!)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
