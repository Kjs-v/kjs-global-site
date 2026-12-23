// The portal's menu on a computer: pinned (always open, the page moves aside) or not (hidden; it slides out over the
// page when the mouse goes to the left edge, or moves there fast). Plain rules, tested in tests/menu-peek.test.mjs;
// useMenu.ts follows the mouse.

export const MENU_WIDTH = 240; // md:w-60 of the sidebar (PortalShell)
export const HIDE_AFTER_MS = 300; // the mouse left the menu: a short slip outside doesn't close it
const EDGE = 2; // px from the left edge of the window
const LEAVE_MARGIN = 16; // px next to the menu that still count as "on it"
// A fast move to the left: at least this far, this fast, ending near the edge, and more sideways than up or down
const FAST_WINDOW_MS = 100;
const FAST_DISTANCE = 120; // px
const FAST_SPEED = 2; // px per ms
const FAST_ZONE = 160; // px from the left edge
const TOP_BAR = 60; // px: the ☰ button is there; hurrying to it must not put the menu over it

export type Point = { x: number; y: number; t: number };

/** The mouse positions of the last moments, with the new one. */
export function follow(trail: Point[], p: Point): Point[] {
  return [...trail.filter((q) => p.t - q.t <= FAST_WINDOW_MS), p];
}

/** Should the hidden menu slide out? `trail`: from follow(), newest last. */
export function shouldOpen(trail: Point[]): boolean {
  const now = trail.at(-1);
  if (!now) return false;
  if (now.x <= EDGE) return true;
  if (now.x > FAST_ZONE || now.y < TOP_BAR) return false;
  return trail.some((p) => {
    const left = p.x - now.x;
    return left >= FAST_DISTANCE && left / Math.max(1, now.t - p.t) >= FAST_SPEED && left > 2 * Math.abs(p.y - now.y);
  });
}

export const isOutside = (x: number) => x > MENU_WIDTH + LEAVE_MARGIN;

/** Unpinned by this pointer (the click's pointerType): does the menu stay out until the pointer leaves it? Only a mouse
 * rests on it: after a finger or a pen it would cover the page until the next tap. '' = keyboard. Older browsers don't
 * say: it closes. */
export const staysOut = (pointerType?: string) => pointerType === 'mouse';

// Remembered in this browser. Storage can be blocked (private mode): then the menu starts hidden, as for a new person.
const KEY = 'kjs_menu_pinned';
type Store = Pick<Storage, 'getItem' | 'setItem'>;
export function readPinned(store: () => Store): boolean {
  try { return store().getItem(KEY) === '1'; } catch { return false; }
}
export function savePinned(store: () => Store, pinned: boolean): void {
  try { store().setItem(KEY, pinned ? '1' : '0'); } catch { /* not remembered */ }
}
