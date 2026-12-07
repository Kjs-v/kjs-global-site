// Small pieces the Employees window's tabs share: the round initials, the status pill, the department chip.
import type { DayState } from './api';
import { initials, STATE_LABEL } from './hierarchy';

// One colour pair per department (by its place in people.ini's list), so a department looks the same everywhere
const TONES = [
  'bg-violet-50 text-violet-700', 'bg-blue-50 text-blue-700', 'bg-amber-50 text-amber-800',
  'bg-emerald-50 text-emerald-700', 'bg-sky-50 text-sky-800', 'bg-rose-50 text-rose-700', 'bg-teal-50 text-teal-700',
];

export function tone(department: string | null, departments: string[]): string {
  const i = department ? departments.indexOf(department) : -1;
  return i < 0 ? 'bg-slate-100 text-slate-700' : TONES[i % TONES.length];
}

export function Avatar({ name, toneClass, size = 'h-8 w-8 text-xs', dot }: {
  name: string; toneClass: string; size?: string; dot?: DayState;
}) {
  const away = dot === 'leave' || dot === 'half_day' ? 'bg-sky-400' : dot === 'absent' ? 'bg-rose-500' : null;
  return (
    <span className={`relative inline-flex shrink-0 items-center justify-center rounded-full font-bold ring-1 ring-slate-200 ${size} ${toneClass}`}>
      {initials(name)}
      {away && <span aria-hidden="true" className={`absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-white ${away}`} />}
    </span>
  );
}

const PILL: Record<DayState, string> = {
  present: 'bg-emerald-50 text-emerald-700', leave: 'bg-sky-50 text-sky-800', half_day: 'bg-sky-50 text-sky-800',
  absent: 'bg-rose-50 text-rose-700', not_in_yet: 'bg-slate-100 text-slate-700', not_joined: 'bg-slate-100 text-slate-700',
  holiday: 'bg-amber-50 text-amber-800', off: 'bg-slate-100 text-slate-700',
};

export function StatePill({ state }: { state: DayState }) {
  return <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${PILL[state]}`}>{STATE_LABEL[state]}</span>;
}

export function DeptChip({ name, toneClass }: { name: string | null; toneClass: string }) {
  return <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${toneClass}`}>{name ?? 'Management'}</span>;
}
