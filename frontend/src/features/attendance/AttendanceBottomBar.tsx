'use client';
// The attendance page's bottom bar: the four sections (with pending counts), Employees, and + Apply Leave
// (moved from the page as is).
import { useState } from 'react';
import type { Me } from '@/shared/lib/api';
import { canSee } from '@/shared/lib/modules';
import PeopleWindow from '@/features/people/PeopleWindow';
import type { LeaveRequest, Regularization } from './api';
import type { ActiveNav } from './AttendanceTopBar';

// The four sections: shown in the bar at the bottom of the page
const SECTIONS: { id: ActiveNav; label: string }[] = [
  { id: 'leaves', label: 'Leave Applications' },
  { id: 'regularization', label: 'Regularization' },
  { id: 'reports', label: 'Reports' },
  { id: 'shifts', label: 'Shift Schedule' },
];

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
    <div className="flex items-center gap-1 border-t border-slate-200 bg-white px-6 py-2 shrink-0 overflow-x-auto">
      {SECTIONS.map((m) => {
        const badge = m.id === 'leaves' ? leaves.filter((l) => l.status === 'pending').length
          : m.id === 'regularization' ? regs.filter((r) => r.status === 'pending').length : 0;
        return (
          <button
            key={m.id}
            onClick={() => setActiveNav(m.id)}
            className={`flex items-center gap-1.5 whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium transition-colors ${
              activeNav === m.id ? 'bg-blue-50 text-[#4E89F8] font-semibold' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
          >
            <span>{m.label}</span>
            {badge > 0 && <span className="rounded-full bg-amber-500 px-1.5 text-[10px] text-white font-bold">{badge}</span>}
          </button>
        );
      })}
      {canSee(me, 'people') && (me.permissions.includes('people.view') || me.permissions.includes('people.manage')) && (
        // Employees › Team's content, as a window over this page (closing it keeps your section, week or month)
        <button onClick={() => setShowPeople(true)}
          className="flex items-center gap-1.5 whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900">
          Employees
        </button>
      )}
      {showPeople && <PeopleWindow onClose={() => setShowPeople(false)} />}
      <button
        onClick={() => onApplyLeave()}
        className="ml-auto whitespace-nowrap rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-2xs hover:bg-slate-50 transition-colors"
      >
        + Apply Leave
      </button>
    </div>
  );
}
