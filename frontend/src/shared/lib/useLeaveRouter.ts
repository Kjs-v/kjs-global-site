'use client';
// router.push / router.replace that first ask "Leave anyway?" while a form is half filled (shared/lib/leave-guard.ts).
// For buttons that move to another page in code (the × in CloseFrom, Quick Find). Links are already covered by
// useLeaveWarning (shells/portal); moves the person didn't ask for (a redirect after a save, after a 401) use the
// plain router.
import { useRouter } from 'next/navigation';
import { useMemo } from 'react';
import { okToLeave } from './leave-guard';

export function useLeaveRouter() {
  const router = useRouter();
  return useMemo(() => ({
    push: (href: string) => { if (okToLeave()) router.push(href); },
    replace: (href: string) => { if (okToLeave()) router.replace(href); },
  }), [router]);
}
