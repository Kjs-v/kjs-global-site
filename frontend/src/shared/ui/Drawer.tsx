'use client';
// A panel that slides in from the right over the page (Leads: Give, Add lead, Import). Full screen on a phone.
// Escape or the × closes it; a click on the dimmed page too. Focus moves into it when it opens.
import { useEffect, useRef } from 'react';

export default function Drawer({ title, onClose, children, wide = false }: {
  title: string; onClose: () => void; children: React.ReactNode; wide?: boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    box.current?.focus();
  }, []);
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 print:hidden"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1}
        onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }}
        className={`flex h-full w-full flex-col overflow-y-auto bg-white shadow-2xl outline-none ${wide ? 'sm:max-w-2xl' : 'sm:max-w-md'}`}>
        <div className="sticky top-0 z-10 flex items-center gap-3 border-b bg-white px-5 py-4">
          <h2 className="text-lg font-bold">{title}</h2>
          <button type="button" onClick={onClose} aria-label={`Close ${title}`}
            className="ml-auto flex h-9 w-9 items-center justify-center rounded-lg text-xl text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100">
            <span aria-hidden>×</span>
          </button>
        </div>
        <div className="flex-1 p-5">{children}</div>
      </div>
    </div>
  );
}
