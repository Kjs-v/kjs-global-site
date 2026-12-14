'use client';
// The attendance page's top bar: Mine / Team tabs (passed in by the page), the week or month arrows, and the
// List / Calendar buttons with the ••• menu of views (moved from the page as is).
import { useState, type ReactNode } from 'react';
import type { MonthView } from './api';
import { shiftMonth, type YearMonth } from './time';

export type ActiveNav = 'list' | 'tabular' | 'calendar' | 'overtime' | 'leaves' | 'regularization' | 'reports' | 'shifts';
// The four views: picked from the ••• menu at the top right
const VIEWS: { id: ActiveNav; label: string }[] = [
  { id: 'list', label: 'List View' },
  { id: 'tabular', label: 'Tabular View' },
  { id: 'calendar', label: 'Calendar View' },
  { id: 'overtime', label: 'Overtime View' },
];

export default function AttendanceTopBar({
  tabs,
  activeNav,
  setActiveNav,
  monthData,
  weekRangeStr,
  setCurMonth,
  shiftWeek,
}: {
  tabs: ReactNode;
  activeNav: ActiveNav;
  setActiveNav: (nav: ActiveNav) => void;
  monthData: MonthView | null;
  weekRangeStr: string;
  setCurMonth: (update: (c: YearMonth) => YearMonth) => void;
  shiftWeek: (days: number) => void;
}) {
  const [showViewsMenu, setShowViewsMenu] = useState(false); // the ••• menu with the four views

  return (
    <div className="flex items-center justify-between border-b border-slate-200 px-6 py-2.5 bg-white shrink-0">
      {/* Mine · Team (attendance.manage): the team's attendance is a tab of Attendance (7 Dec) */}
      {/* Left and right take equal room, so the date control stays in the middle with or without the switch */}
      <div className="flex flex-1 basis-0 items-center">{tabs}</div>

      {/* Centered Date Range Navigator matching reference */}
      <div className="flex items-center rounded border border-slate-300 bg-white text-xs font-semibold text-slate-700 shadow-2xs">
        <button
          onClick={() => (activeNav === 'calendar' ? setCurMonth((c) => shiftMonth(c, -1)) : shiftWeek(-7))}
          className="px-3 py-1.5 hover:bg-slate-50 text-slate-600 transition-colors"
          title="Previous"
        >
          ❮
        </button>
        <div className="px-5 py-1.5 min-w-[14rem] text-center border-x border-slate-200 font-medium text-slate-800">
          {activeNav === 'calendar'
            ? monthData ? `${monthData.month_name} ${monthData.year}` : '…'
            : weekRangeStr}
        </div>
        <button
          onClick={() => (activeNav === 'calendar' ? setCurMonth((c) => shiftMonth(c, 1)) : shiftWeek(7))}
          className="px-3 py-1.5 hover:bg-slate-50 text-slate-600 transition-colors"
          title="Next"
        >
          ❯
        </button>
      </div>

      {/* Right View Quick Icons matching reference */}
      <div className="flex flex-1 basis-0 items-center justify-end gap-1 text-slate-500">
        <div className="flex items-center rounded border border-slate-300 overflow-hidden shadow-2xs">
          <button
            onClick={() => setActiveNav('list')}
            className={`px-2.5 py-1.5 text-xs transition-colors ${activeNav === 'list' ? 'bg-slate-200 text-slate-900 font-bold' : 'bg-white text-slate-600 hover:bg-slate-50'}`}
            title="List View"
          >
            ▦
          </button>
          <button
            onClick={() => setActiveNav('calendar')}
            className={`px-2.5 py-1.5 text-xs border-l border-slate-300 transition-colors ${activeNav === 'calendar' ? 'bg-slate-200 text-slate-900 font-bold' : 'bg-white text-slate-600 hover:bg-slate-50'}`}
            title="Calendar View"
          >
            📅
          </button>
        </div>
        {/* ••• opens the list of views (they used to be in the page's own left sidebar) */}
        <div className="relative">
          <button
            onClick={() => setShowViewsMenu(!showViewsMenu)}
            aria-haspopup="menu"
            aria-expanded={showViewsMenu}
            className={`px-2.5 py-1.5 rounded border border-slate-300 text-xs shadow-2xs font-bold transition-colors ${showViewsMenu ? 'bg-slate-200 text-slate-900' : 'bg-white text-slate-600 hover:bg-slate-50'}`}
            title="Views"
          >
            •••
          </button>
          {showViewsMenu && (
            <>
              {/* Click anywhere else to close */}
              <div className="fixed inset-0 z-20" onClick={() => setShowViewsMenu(false)} />
              <div role="menu" className="absolute right-0 mt-1 w-44 rounded border border-slate-200 bg-white py-1 shadow-lg z-30 text-xs">
                <p className="px-3 py-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Views</p>
                {VIEWS.map((v) => (
                  <button
                    key={v.id}
                    role="menuitem"
                    onClick={() => {
                      setActiveNav(v.id);
                      setShowViewsMenu(false);
                    }}
                    className={`w-full text-left px-3 py-1.5 transition-colors ${activeNav === v.id ? 'bg-blue-50 text-[#4E89F8] font-semibold' : 'text-slate-700 hover:bg-slate-100'}`}
                  >
                    {v.label}
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
