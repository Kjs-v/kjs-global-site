'use client';
// The × at the top right of a page opened from another page (a link with ?from=<the page it came from>), on a
// computer only: a phone has its own back button. × goes back to that page. Only a path on this site is followed
// (safeNext: never another website, never the login page); anything else goes to the person's start page.
// Pages that are not in the menu (opened only from a button or a notification) show × even without ?from=:
// it goes to the start page, so there is always a way out.
import { usePathname, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { safeNext } from '@/shared/lib/safe-url';
import { useMe } from '@/shared/lib/me';
import { useLeaveRouter } from '@/shared/lib/useLeaveRouter';
import { mayOpen, OFF_MENU } from './nav';

function Close() {
  const from = useSearchParams().get('from');
  const path = usePathname().replace(/^\/[^/]+(?=\/(admin|employee)(\/|$))/, ''); // a locale prefix
  const router = useLeaveRouter(); // a half-filled form: "Leave anyway?" first
  const me = useMe();
  if (from === null && !OFF_MENU.some((p) => path === p || path.startsWith(p + '/'))) return null;
  const home = mayOpen('/admin/dashboard', me.permissions) ? '/admin/dashboard' : '/employee/dashboard';
  const back = (from !== null && safeNext(from)) || home;
  return (
    // A row of its own above the page (not on top of it), so it never covers the page's own buttons or fields
    <div data-closefrom className="mb-2 hidden justify-end lg:flex print:hidden">
      <button type="button" onClick={() => router.replace(back)} aria-label="Close and go back"
        className="flex h-9 w-9 items-center justify-center rounded-full text-xl text-slate-600 ring-1 ring-slate-200 hover:bg-stone-100 hover:text-slate-900">
        <span aria-hidden>×</span>
      </button>
    </div>
  );
}

// useSearchParams needs a Suspense boundary
export default function CloseFrom() {
  return <Suspense fallback={null}><Close /></Suspense>;
}
