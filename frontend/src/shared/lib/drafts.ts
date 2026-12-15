// Drafts of half-filled portal forms, kept in this browser (localStorage) so someone who leaves a form by mistake
// finds it filled in when they come back. Plain functions with no React, so the tests can run them; the hook that
// forms use is useDraft.ts.
//   - One draft per person and form: `kjs_draft:<user id>:<form name>` (an edit form adds the record's id to its name).
//   - Kept `draft_hours` (config/portal.ini, sent in /auth/me); older ones are thrown away when read.
//   - Never kept: passwords, PINs, OTPs, card numbers and the like (by field name), and picked files.
//   - Removed when the form is sent or cancelled (useDraft's clear), and all of them on log out (clearAllDrafts).

export const DRAFT_PREFIX = 'kjs_draft:';
/** Used until /auth/me says otherwise (config/portal.ini draft_hours is the real value). */
export const FALLBACK_DRAFT_HOURS = 8;

/** The part of localStorage drafts use (a fake one in the tests). */
export type DraftStore = Pick<Storage, 'getItem' | 'setItem' | 'removeItem' | 'key' | 'length'>;

export const draftKey = (userId: number, form: string) => `${DRAFT_PREFIX}${userId}:${form}`;

// A field is secret when one word of its name is one of these (newPassword, card_number, otp, pin…). By whole
// words, so "shipping" or "spinner" don't count as a PIN.
const SECRET_WORDS = new Set(['password', 'passwd', 'passcode', 'pass', 'pwd', 'pin', 'mpin', 'tpin', 'otp', 'cvv', 'cvc', 'secret', 'token', 'upi', 'aadhaar', 'aadhar']);
// Two words together (cardNo, api_key)
const SECRET_PAIRS = ['cardnumber', 'cardno', 'cardnum', 'apikey', 'privatekey'];
const words = (name: string) => name.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
export function isSecretField(name: string): boolean {
  const w = words(name);
  return w.some((x, i) => SECRET_WORDS.has(x) || SECRET_PAIRS.includes(x) || SECRET_PAIRS.includes(x + (w[i + 1] ?? '')));
}

const isFile = (v: unknown) => typeof Blob !== 'undefined' && v instanceof Blob;

/** The value without secret fields and picked files (at any depth). undefined = nothing left worth keeping. */
export function keepable(value: unknown): unknown {
  if (isFile(value)) return undefined;
  if (Array.isArray(value)) return value.filter((v) => !isFile(v)).map(keepable);
  if (value && typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value)) {
      if (isSecretField(k)) continue;
      const kept = keepable(v);
      if (kept !== undefined) out[k] = kept;
    }
    return out;
  }
  return value;
}

const text = (v: unknown) => JSON.stringify(v ?? null);
export const sameValue = (a: unknown, b: unknown) => text(a) === text(b);

type Saved = { at: number; value: unknown };

/** The draft, if there is one younger than `hours`. An old or broken one is removed. */
export function readDraft<T>(store: DraftStore, key: string, hours: number, now: number): T | null {
  try {
    const raw = store.getItem(key);
    if (!raw) return null;
    const saved = JSON.parse(raw) as Saved;
    if (typeof saved?.at !== 'number' || now - saved.at > hours * 3_600_000 || now < saved.at) {
      store.removeItem(key);
      return null;
    }
    return saved.value as T;
  } catch {
    try { store.removeItem(key); } catch {}
    return null;
  }
}

/** Keeps the value (secrets and files left out). The same value already kept: nothing changes, so its age
 *  still counts from when it was typed. Storage full or blocked: nothing is kept, no error. */
export function writeDraft(store: DraftStore, key: string, value: unknown, now: number): void {
  const kept = keepable(value);
  try {
    const raw = store.getItem(key);
    if (raw && sameValue((JSON.parse(raw) as Saved).value, kept)) return;
  } catch {}
  try {
    store.setItem(key, JSON.stringify({ at: now, value: kept } satisfies Saved));
  } catch {}
}

export function removeDraft(store: DraftStore, key: string): void {
  try { store.removeItem(key); } catch {}
}

/** Log out: every draft in this browser goes, whoever's it was (the next person may be someone else). */
export function clearAllDrafts(store: DraftStore): void {
  try {
    const keys: string[] = [];
    for (let i = 0; i < store.length; i++) {
      const k = store.key(i);
      if (k?.startsWith(DRAFT_PREFIX)) keys.push(k);
    }
    for (const k of keys) store.removeItem(k);
  } catch {}
}

/** Each time the portal opens: drafts older than `hours` go, anyone's (a session that ran out, a closed browser:
 *  nobody pressed Log out, but nothing is kept past draft_hours on a shared computer). */
export function sweepOldDrafts(store: DraftStore, hours: number, now: number): void {
  try {
    const keys: string[] = [];
    for (let i = 0; i < store.length; i++) {
      const k = store.key(i);
      if (k?.startsWith(DRAFT_PREFIX)) keys.push(k);
    }
    for (const k of keys) readDraft(store, k, hours, now); // reading removes an old or broken one
  } catch {}
}

/** What the form gets back: the kept fields over the form's starting value, so a field left out (a password, a
 *  file, a field added since) keeps its starting value. */
export function restoredValue<T>(start: T, saved: unknown): T {
  if (start && saved && typeof start === 'object' && typeof saved === 'object' && !Array.isArray(start) && !Array.isArray(saved))
    return { ...start, ...(saved as object) } as T;
  return saved as T;
}

// ---------- Plain forms (fields read from the page, not from React state): useFormDraft.ts ----------

/** The part of a form field the draft reads (an <input>, <select> or <textarea>; a stand-in in the tests). */
export type FieldLike = {
  tagName: string; type?: string; name?: string; id?: string; value: string; checked?: boolean; multiple?: boolean;
  selectedOptions?: ArrayLike<{ value: string }>;
};
export type FieldValues = Record<string, string | boolean | string[]>;

// Never kept: passwords and files, hidden fields (worked out by the page, e.g. the phone box's "+91 …") and buttons
const SKIP_TYPES = new Set(['password', 'file', 'hidden', 'submit', 'button', 'reset', 'image']);

/** A field's name in the draft: its `name`, else its `id` (the phone box's number field has only an id). */
export function fieldKey(el: FieldLike): string | null {
  const tag = el.tagName.toLowerCase();
  if (!['input', 'select', 'textarea'].includes(tag)) return null;
  if (tag === 'input' && SKIP_TYPES.has((el.type ?? 'text').toLowerCase())) return null;
  const key = el.name || el.id;
  return key && !isSecretField(key) ? key : null;
}

/** What is typed in a form, by field: text as text, a lone checkbox as yes / no, a group of checkboxes with one name
 *  as the list of ticked values, a radio group as the picked value, a multi-select as the list of picked values. */
export function readFields(elements: ArrayLike<FieldLike>): FieldValues {
  const all = Array.from(elements);
  const out: FieldValues = {};
  const count: Record<string, number> = {};
  for (const el of all) {
    const k = fieldKey(el);
    if (k && (el.type ?? '').toLowerCase() === 'checkbox') count[k] = (count[k] ?? 0) + 1;
  }
  for (const el of all) {
    const k = fieldKey(el);
    if (!k) continue;
    const type = (el.type ?? '').toLowerCase();
    if (type === 'checkbox') {
      if (count[k] === 1) out[k] = !!el.checked;
      else out[k] = [...((out[k] as string[] | undefined) ?? []), ...(el.checked ? [el.value] : [])];
    } else if (type === 'radio') {
      if (el.checked) out[k] = el.value;
      else if (!(k in out)) out[k] = '';
    } else if (el.tagName.toLowerCase() === 'select' && el.multiple) {
      out[k] = Array.from(el.selectedOptions ?? []).map((o) => o.value);
    } else out[k] = el.value;
  }
  return out;
}
