// "You have unsaved changes. Leave anyway?" Forms with something typed and not sent (useDraft's `dirty`) say so here;
// the portal asks before a link, the sidebar or Quick Find takes the person away, and the browser asks before the tab
// is closed or reloaded. What was typed is also kept as a draft (drafts.ts), so leaving anyway loses nothing for
// draft_hours. Not caught: the browser's Back button (the draft covers it).

export const LEAVE_TEXT = 'You have unsaved changes. Leave anyway?';

const unsaved = new Set<string>();

function onBeforeUnload(e: BeforeUnloadEvent) {
  e.preventDefault(); // the browser shows its own "Leave site?" (it doesn't show our text)
  e.returnValue = ''; // older browsers need this as well
}
function syncTabClose() {
  if (typeof window === 'undefined') return;
  if (unsaved.size) window.addEventListener('beforeunload', onBeforeUnload);
  else window.removeEventListener('beforeunload', onBeforeUnload);
}

/** A form (by its own id) has, or no longer has, something typed and not sent. */
export function setUnsaved(id: string, on: boolean): void {
  if (on) unsaved.add(id);
  else unsaved.delete(id);
  syncTabClose();
}

export const hasUnsaved = () => unsaved.size > 0;

/** Ask before leaving, only when something is unsaved. Yes: the marks are dropped (the pages are going away), so
 *  the person isn't asked a second time on the way out. */
export function okToLeave(ask: (text: string) => boolean = (t) => window.confirm(t)): boolean {
  if (!hasUnsaved()) return true;
  if (!ask(LEAVE_TEXT)) return false;
  unsaved.clear();
  syncTabClose();
  return true;
}

/** Does this click on a link take the person away from the page in this tab? Not: another button than the left,
 *  Ctrl / ⌘ / Shift / Alt (new tab or window), target=_blank, a download, another site, or the same page (only the
 *  #part or nothing changes). */
export function leavesPage(
  click: { button: number; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean; altKey: boolean; defaultPrevented: boolean },
  link: { href: string; target: string; download: boolean },
  here: string,
): boolean {
  if (click.defaultPrevented || click.button !== 0 || click.ctrlKey || click.metaKey || click.shiftKey || click.altKey) return false;
  if ((link.target && link.target !== '_self') || link.download) return false;
  let to: URL, now: URL;
  try {
    now = new URL(here);
    to = new URL(link.href, now);
  } catch {
    return false;
  }
  if (to.origin !== now.origin) return false;
  return to.pathname !== now.pathname || to.search !== now.search;
}
