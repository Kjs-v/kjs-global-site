'use client';
// A panel that slides in from the right over the page (Leads: Give, Add lead, Import). Full screen on a phone.
// Escape or the × closes it; a click on the dimmed page too. Focus moves into it when it opens. Escape inside a
// pop-up of its own (a nested dialog) or already handled never closes it. `ask`: a question first (a form that would
// lose what was typed), e.g. "Close? What you typed is lost."
import { useEffect, useRef } from 'react';

export default function Drawer({ title, onClose, children, wide = false, ask }: {
  title: string; onClose: () => void; children: React.ReactNode; wide?: boolean; ask?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const close = () => { if (!ask || confirm(ask)) onClose(); };
  useEffect(() => {
    box.current?.focus();
  }, []);
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 print:hidden"
      onClick={(e) => { if (e.target === e.currentTarget) close(); }}>
      <div ref={box} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1}
        onKeyDown={(e) => {
          const inner = (e.target as HTMLElement).closest('[role="dialog"]');
          if (e.key === 'Escape' && !e.defaultPrevented && inner === box.current) close();
        }}
        className={`flex h-full w-full flex-col overflow-y-auto bg-white shadow-2xl outline-none ${wide ? 'sm:max-w-2xl' : 'sm:max-w-md'}`}>
        <div className="sticky top-0 z-10 flex items-center gap-3 border-b bg-white px-5 py-4">
          <h2 className="text-lg font-bold">{title}</h2>
          <button type="button" onClick={close} aria-label={`Close ${title}`}
            className="ml-auto flex h-9 w-9 items-center justify-center rounded-lg text-xl text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100">
            <span aria-hidden>×</span>
          </button>
        </div>
        <div className="flex-1 p-5">{children}</div>
      </div>
    </div>
  );
}
