// Codes from the server in plain words, for staff screens (Activity log): "board.step_done" -> "Board: step done",
// { new_status: "closed", by_admin: true } -> "New status: closed", "By admin: yes". Never raw JSON on a page.

const MAX = 200; // a long value (a message, a summary) is cut here, with "…"

/** "step_done" / "stepDone" -> "step done"; the first letter capitalised when `cap`. */
export function words(code: string, cap = false): string {
  const w = code.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/[_-]+/g, ' ').trim().toLowerCase();
  return cap && w ? w[0].toUpperCase() + w.slice(1) : w;
}

/** "board.step_done" -> "Board: step done"; a code without a dot -> "Step done". */
export function actionWords(action: string): string {
  const dot = action.indexOf('.');
  if (dot < 0) return words(action, true);
  return `${words(action.slice(0, dot), true)}: ${words(action.slice(dot + 1))}`;
}

/** One value as short text: yes / no, lists joined, nested objects as "a: 1, b: 2", empty as "—". */
export function valueWords(v: unknown): string {
  let out: string;
  if (v === null || v === undefined || v === '') out = '—';
  else if (typeof v === 'boolean') out = v ? 'yes' : 'no';
  else if (Array.isArray(v)) out = v.length ? v.map(valueWords).join(', ') : '—';
  else if (typeof v === 'object') {
    const e = Object.entries(v as Record<string, unknown>);
    out = e.length ? e.map(([k, x]) => `${words(k)}: ${valueWords(x)}`).join(', ') : '—';
  } else out = String(v);
  return out.length > MAX ? `${out.slice(0, MAX - 1)}…` : out;
}

/** The details of a change as label / value pairs, in the server's order. */
export function detailWords(after: Record<string, unknown> | null | undefined): { label: string; value: string }[] {
  if (!after) return [];
  return Object.entries(after).map(([k, v]) => ({ label: words(k, true), value: valueWords(v) }));
}
