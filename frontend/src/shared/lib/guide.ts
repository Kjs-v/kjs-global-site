// "Show me": KJS Bot hands a filled-in request to a page's own form, which then fills itself in step by step.
// Kept in memory only: a reload forgets it, and nothing is ever sent from here.
export type Guide = { form: string; id: number; values: Record<string, unknown>; again?: boolean };
// again: opened before and not finished: its draft holds what was typed, so nothing is filled in a second time

/** The end of the draft's name of a form opened by Show me (its own: never mixed with something half typed). */
export const shownDraft = (id: number) => `shown-${id}`;

type Listener = (g: Guide) => void;

const WAIT_MS = 60_000; // a page opened much later must not start filling a form nobody remembers asking for
let waiting: { guide: Guide; at: number } | null = null;
const listeners = new Map<string, Set<Listener>>();
const started = new Set<() => void>();

/** Give it to the form's page: now if that page is open, else when it opens. */
export function startGuide(guide: Guide, now = Date.now()): void {
  waiting = { guide, at: now };
  for (const f of started) f();
  hand(guide.form, now);
}

function hand(form: string, now: number): void {
  const open = [...(listeners.get(form) ?? [])].at(-1);
  if (!waiting || waiting.guide.form !== form || !open) return;
  const { guide, at } = waiting;
  waiting = null; // once only
  if (now - at <= WAIT_MS) open(guide);
}

/** The page with this form listens while it is open. Returns the "stop listening". */
export function onGuide(form: string, listener: Listener, now = Date.now()): () => void {
  const set = listeners.get(form) ?? new Set<Listener>();
  listeners.set(form, set.add(listener));
  hand(form, now);
  return () => { set.delete(listener); };
}

/** Told when any guide starts (on a phone the bot's window must get out of the way). */
export function onGuideStart(f: () => void): () => void {
  started.add(f);
  return () => { started.delete(f); };
}
