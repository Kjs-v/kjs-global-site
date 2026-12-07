'use client';
// Employees as a pop-up window on the attendance page (its bottom bar's "Employees" button): the same content as
// Employees › Team (PeopleView), opened over the page so the section, week or month you were on is still there when
// you close it (× , Escape or a click outside). The same content as the Team page: one home, and a quick shortcut.
import { useEffect } from 'react';
import PeopleView from './PeopleView';

export default function PeopleWindow({ onClose }: { onClose: () => void }) {
  useEffect(() => { // Escape closes, as the other windows do
    // An open picker list takes Escape first (it calls preventDefault): then only the list closes
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 px-4 py-7" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Employees" onClick={(e) => e.stopPropagation()} className="relative w-full max-w-[1180px]">
        <button type="button" onClick={onClose} aria-label="Close Employees"
          className="absolute -top-3 -right-3 z-10 flex h-9 w-9 items-center justify-center rounded-full bg-white text-lg text-slate-600 shadow ring-1 ring-slate-200 hover:bg-slate-50">✕</button>
        <PeopleView />
      </div>
    </div>
  );
}
