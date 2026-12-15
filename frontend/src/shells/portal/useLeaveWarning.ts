'use client';
// "Leave anyway?" on links (shared/lib/leave-guard.ts): while a form has something typed and not sent, a click on
// any link that leaves the page (sidebar, heading, menu, a link in the page) asks first. Used once, by PortalShell.
import { useEffect } from 'react';
import { IN_PAGE, hasUnsaved, leavesPage, okToLeave } from '@/shared/lib/leave-guard';

export function useLeaveWarning() {
  // Listened to on window in the capture phase: window comes before document, where React (the link, the sidebar's
  // own handler) and other capture listeners (the loading bar, NavigationProgress; the Employees page) sit, so a No
  // stops all of them (PR #142 review).
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null;
      if (!a || !hasUnsaved() || a.closest(`[${IN_PAGE}]`) || !leavesPage(e, { href: a.href, target: a.target, download: a.hasAttribute('download') }, window.location.href)) return;
      if (okToLeave()) return;
      e.preventDefault();
      e.stopPropagation();
    };
    window.addEventListener('click', onClick, true);
    return () => window.removeEventListener('click', onClick, true);
  }, []);
}
