'use client';
// A panel that opens over a page (the dashboard's approvals and staff, Today's My activity), with a × back to the page,
// on every screen size. The page keeps which panel is open in its address (?open=...), so reload and Back work.

export default function ClosablePanel({ label, onClose, children }: { label: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <button type="button" onClick={onClose} aria-label={`Close ${label}`}
          className="flex h-9 w-9 items-center justify-center rounded-full text-xl text-slate-600 ring-1 ring-slate-200 hover:bg-stone-100 hover:text-slate-900">
          <span aria-hidden>×</span>
        </button>
      </div>
      {children}
    </div>
  );
}
