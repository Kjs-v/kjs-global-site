'use client';
// The attendance page's bottom bar: the four sections (with pending counts), Employees, and + Apply Leave.
// Bold, coloured buttons with an icon each (22 Dec). Clicking the open section again goes back to the week list.
// On a phone only the icon and count show; the name stays in the tooltip and aria-label.
import { useState, type ReactNode } from 'react';
import type { Me } from '@/shared/lib/api';
import { canSee } from '@/shared/lib/modules';
import PeopleWindow from '@/features/people/PeopleWindow';
import type { LeaveRequest, Regularization } from './api';
import type { ActiveNav } from './AttendanceTopBar';

// Small stroke icons (inline, so no icon library): 18px, drawn in the button's text colour
const icon = (d: ReactNode) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">{d}</svg>
);
const CALENDAR_CHECK = icon(<><rect x="3" y="4.5" width="18" height="16" rx="2" /><path d="M3 9.5h18M8 2.5v4M16 2.5v4M9 15l2 2 4-4" /></>);
const CLOCK = icon(<><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>);
const CHART = icon(<path d="M4 20V10M10 20V4M16 20v-7M21 20H3" />);
const CALENDAR_LIST = icon(<><rect x="3" y="4.5" width="18" height="16" rx="2" /><path d="M3 9.5h18M8 2.5v4M16 2.5v4M7 14h4M7 17h7" /></>);
const PEOPLE = icon(<><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6" /><circle cx="17.5" cy="9" r="2.5" /><path d="M17 14.2c2.6.3 4.5 2.4 4.5 5.3" /></>);
const PLUS = icon(<path d="M12 5v14M5 12h14" />);

// The four sections: each with its icon and colours (idle: tinted; open: solid with white text)
const SECTIONS: { id: ActiveNav; label: string; icon: ReactNode; idle: string; open: string }[] = [
  { id: 'leaves', label: 'Leave Applications', icon: CALENDAR_CHECK,
    idle: 'border-blue-300 bg-blue-50 text-blue-800 hover:brightness-95', open: 'border-transparent bg-blue-600 text-white' },
  { id: 'regularization', label: 'Regularization', icon: CLOCK,
    idle: 'border-amber-300 bg-amber-50 text-amber-800 hover:brightness-95', open: 'border-transparent bg-amber-700 text-white' },
  { id: 'reports', label: 'Reports', icon: CHART,
    idle: 'border-green-300 bg-green-50 text-green-700 hover:brightness-95', open: 'border-transparent bg-green-700 text-white' },
  { id: 'shifts', label: 'Shift Schedule', icon: CALENDAR_LIST,
    idle: 'border-violet-300 bg-violet-50 text-violet-800 hover:brightness-95', open: 'border-transparent bg-violet-600 text-white' },
];

const BTN = 'flex h-11 items-center gap-2 whitespace-nowrap rounded-lg border-[1.5px] px-3 text-sm font-bold transition-colors';

export default function AttendanceBottomBar({
  me,
  activeNav,
  setActiveNav,
  leaves,
  regs,
  onApplyLeave,
}: {
  me: Me;
  activeNav: ActiveNav;
  setActiveNav: (nav: ActiveNav) => void;
  leaves: LeaveRequest[];
  regs: Regularization[];
  onApplyLeave: () => void;
}) {
  const [showPeople, setShowPeople] = useState(false); // the Employees window (people.view or people.manage, area people)

  return (
    <div className="flex items-center gap-2 border-t border-slate-200 bg-white px-4 py-2 shrink-0 overflow-x-auto">
      {SECTIONS.map((m) => {
        const badge = m.id === 'leaves' ? leaves.filter((l) => l.status === 'pending').length
          : m.id === 'regularization' ? regs.filter((r) => r.status === 'pending').length : 0;
        const isOpen = activeNav === m.id;
        return (
          <button
            key={m.id}
            onClick={() => setActiveNav(isOpen ? 'list' : m.id)}
            aria-label={m.label}
            aria-pressed={isOpen}
            title={isOpen ? `${m.label} (click again for the week)` : m.label}
            className={`${BTN} ${isOpen ? m.open : m.idle}`}
          >
            {m.icon}
            <span className="hidden sm:inline">{m.label}</span>
            {badge > 0 && (
              <span className={`rounded-full px-1.5 text-[11px] font-bold ${isOpen ? 'bg-white text-slate-900' : 'bg-amber-500 text-white'}`}>
                {badge}
              </span>
            )}
          </button>
        );
      })}
      {canSee(me, 'people') && (me.permissions.includes('people.view') || me.permissions.includes('people.manage')) && (
        // Employees › Team's content, as a window over this page (closing it keeps your section, week or month)
        <button onClick={() => setShowPeople(true)} aria-label="Employees" title="Employees"
          className={`${BTN} border-slate-300 bg-slate-50 text-slate-800 hover:bg-slate-100`}>
          {PEOPLE}
          <span className="hidden sm:inline">Employees</span>
        </button>
      )}
      {showPeople && <PeopleWindow onClose={() => setShowPeople(false)} />}
      <button
        onClick={() => onApplyLeave()}
        aria-label="Apply Leave"
        title="Apply Leave"
        className={`${BTN} ml-auto border-green-600 bg-green-600 text-white shadow-sm hover:bg-green-700`}
      >
        {PLUS}
        <span className="hidden sm:inline">Apply Leave</span>
      </button>
    </div>
  );
}
