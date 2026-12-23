'use client';
// The title row of a page or view opened from another page's options (an attendance section, Meetings, a settings
// page): its name on the left and a round × on the right, on every screen size. × goes back to the page in ?from=
// when there is one (the page it was opened from; safeNext: only our own pages), else to `backTo`; or it runs
// `onClose` for a view inside the same page. Either way it asks "Leave anyway?" first while a form is half filled.
// data-closebar: the portal's own × (shells/portal/CloseFrom) hides itself on a page that has this one, so a page
// never shows two (app/globals.css).
import { okToLeave } from '@/shared/lib/leave-guard';
import { safeNext } from '@/shared/lib/safe-url';
import { useLeaveRouter } from '@/shared/lib/useLeaveRouter';

type Props = {
  title: string;
  /** Where × goes, in words, for screen readers and the tooltip: "Attendance", "Settings" */
  backLabel: string;
  sub?: React.ReactNode;
  children?: React.ReactNode; // buttons or filters beside the title
  /** May this person open a page? A ?from= page they may not open is skipped for `backTo` (pass nav.ts mayOpen). */
  canOpen?: (path: string) => boolean;
} & ({ backTo: string; onClose?: never } | { onClose: () => void; backTo?: never });

export default function CloseBar({ title, backLabel, sub, children, backTo, onClose, canOpen }: Props) {
  const router = useLeaveRouter();
  const close = () => {
    if (onClose) {
      if (okToLeave()) onClose();
      return;
    }
    // Read at the click (no useSearchParams: no Suspense needed on every page that shows this)
    const from = new URLSearchParams(window.location.search).get('from');
    const back = safeNext(from);
    // canOpen checks the page itself: /admin/dashboard?open=staff is /admin/dashboard
    router.replace(back && (!canOpen || canOpen(back.split(/[?#]/)[0])) ? back : (backTo as string));
  };
  return (
    <div data-closebar className="flex items-start gap-3">
      <div className="min-w-0 flex-1">
        {/* The same heading as PageTitle (shared/ui/ui.tsx), so a page looks the same with or without its × */}
        <h1 className="text-2xl font-bold newlook:font-display newlook:text-[28px] newlook:font-extrabold newlook:tracking-tight newlook:text-portal-ink">{title}</h1>
        {sub && <div className="text-sm text-slate-500 newlook:mt-1 newlook:text-[15px] newlook:text-portal-muted">{sub}</div>}
        {/* Under the title, so × keeps the top right on a phone too */}
        {children && <div className="mt-2 flex flex-wrap items-end gap-2">{children}</div>}
      </div>
      <button type="button" onClick={close} aria-label={`Close and go back to ${backLabel}`} title={`Close (back to ${backLabel})`}
        className="flex h-11 w-11 shrink-0 print:hidden items-center justify-center rounded-full bg-white text-xl text-slate-600 ring-1 ring-slate-200 hover:bg-stone-100 hover:text-slate-900">
        <span aria-hidden>×</span>
      </button>
    </div>
  );
}
