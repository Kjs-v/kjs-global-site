// "You have unsaved changes. Leave anyway?" Forms with something typed and not sent (useDraft's `dirty`) say so here;
// the portal asks before a link, the sidebar or Quick Find takes the person away, and the browser asks before the tab
// is closed or reloaded. What was typed is also kept as a draft (drafts.ts), so leaving anyway loses nothing for
// draft_hours. Not caught: the browser's Back button (the draft covers it).

export const LEAVE_TEXT = 'You have unsaved changes. Leave anyway?';

const unsaved = new Set<string>();
let leaving = false; // "Yes, leave" was just answered: this move asks nothing more (the browser's "Leave site?" too)

function onBeforeUnload(e: BeforeUnloadEvent) {
  e.preventDefault(); // the browser shows its own "Leave site?" (it doesn't show our text)
  e.returnValue = ''; // older browsers need this as well
}
function syncTabClose() {
  if (typeof window === 'undefined') return;
  if (unsaved.size && !leaving) window.addEventListener('beforeunload', onBeforeUnload);
  else window.removeEventListener('beforeunload', onBeforeUnload);
}

/** A form (by its own id) has, or no longer has, something typed and not sent. */
export function setUnsaved(id: string, on: boolean): void {
  if (on) unsaved.add(id);
  else unsaved.delete(id);
  syncTabClose();
}

export const hasUnsaved = () => unsaved.size > 0;

/** Ask before leaving, only when something is unsaved. Yes: this one move asks nothing more (a second check on
 *  the way, the browser's "Leave site?"), but the forms stay marked: a form still on screen afterwards (a ?tab=
 *  link, a move that didn't happen) still asks the next time. */
export function okToLeave(ask: (text: string) => boolean = (t) => window.confirm(t)): boolean {
  if (!hasUnsaved() || leaving) return true;
  if (!ask(LEAVE_TEXT)) return false;
  leaving = true;
  syncTabClose();
  setTimeout(() => {
    leaving = false; // the move has started (a page load has already passed its "Leave site?" by now)
    syncTabClose();
  }, 0);
  return true;
}

/** A link marked `data-in-page` only changes what is shown on this page (its own click handler stops the move), so
 *  leaving is never asked for it. */
export const IN_PAGE = 'data-in-page';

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
