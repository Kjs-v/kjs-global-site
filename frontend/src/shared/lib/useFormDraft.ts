'use client';
// useDraft for a plain form: one whose fields are read from the page when it is sent (new FormData), not kept in
// React state. Same rules (drafts.ts), same answer (Draft: restored, dirty, discard, clear), same "Leave anyway?".
//
//   const form = useRef<HTMLFormElement>(null);
//   const draft = useFormDraft('new-lead', form);
//   <form ref={form} ...>   ...on a successful send, and on Cancel: draft.clear()
//
// Fields are found by `name`, else `id`. Passwords, files and hidden fields are never kept.
// `ready`: the form is on the page with its starting values (an edit form: the record is loaded and shown).
// `version`: the form was drawn again (React key changed, e.g. Add lead filled from a file): it is read again.
import { type RefObject, useContext, useEffect, useId, useRef, useState } from 'react';
import { MeContext } from './me';
import { setUnsaved } from './leave-guard';
import { FALLBACK_DRAFT_HOURS, type FieldLike, type FieldValues, draftKey, draftStore, fieldKey, mergeDraft, readFields, readSaved, removeDraft, sameValue, writeDraft } from './drafts';
import type { Draft } from './useDraft';

const store = draftStore; // null when the browser blocks storage: no drafts, nothing breaks
type Field = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;
const fieldsOf = (form: HTMLFormElement) => Array.from(form.elements).filter((e): e is Field => fieldKey(e as unknown as FieldLike) !== null);

/** Puts values back into the fields, so that React hears it too (a field it controls, like the phone number):
 *  the browser's own value setter, then an input event; a box to tick is clicked. */
function fillFields(form: HTMLFormElement, values: FieldValues) {
  for (const el of fieldsOf(form)) {
    const k = fieldKey(el as unknown as FieldLike)!;
    if (!(k in values)) continue;
    const want = values[k];
    const type = el instanceof HTMLInputElement ? el.type : '';
    if (type === 'checkbox' || type === 'radio') {
      const input = el as HTMLInputElement;
      const on = typeof want === 'boolean' ? want : Array.isArray(want) ? want.includes(input.value) : want === input.value;
      if (input.checked === on) continue;
      if (on || type === 'checkbox') input.click();
      else {
        // A radio can't be unticked by a click (Discard back to "none picked"): set it, then say so
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'checked')?.set?.call(input, false);
        input.dispatchEvent(new Event('change', { bubbles: true }));
      }
    } else if (el instanceof HTMLSelectElement && el.multiple && Array.isArray(want)) {
      for (const o of Array.from(el.options)) o.selected = want.includes(o.value);
      el.dispatchEvent(new Event('change', { bubbles: true }));
    } else if (typeof want === 'string' && el.value !== want) {
      const proto = Object.getPrototypeOf(el) as object;
      Object.getOwnPropertyDescriptor(proto, 'value')?.set?.call(el, want);
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    }
  }
}

export function useFormDraft(name: string, formRef: RefObject<HTMLFormElement | null>, opts: { ready?: boolean; version?: unknown } = {}): Draft {
  const me = useContext(MeContext);
  const ready = opts.ready ?? true;
  const key = me && ready ? draftKey(me.id, name) : null;
  const hours = me?.draft_hours ?? FALLBACK_DRAFT_HOURS;

  const start = useRef<FieldValues | null>(null); // the form before any typing (kept when the form is drawn again)
  const sent = useRef<FieldValues | null>(null); // what was on the form at the last clear
  const seen = useRef<string | null>(null); // the key the draft was read for
  const bound = useRef<{ form: HTMLFormElement | null; version: unknown }>({ form: null, version: undefined });
  // The form on the page: one drawn again (after a load error and Retry, the page put it back) is watched again
  const [formNow, setFormNow] = useState<HTMLFormElement | null>(null);
  // After every render on purpose (a ref changes without one); it settles at once: set only when it differs
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (formRef.current !== formNow) setFormNow(formRef.current);
  });
  const [restored, setRestored] = useState(false);
  const [changed, setChanged] = useState(false);
  const [dirty, setDirty] = useState(false);

  const id = useId();
  useEffect(() => {
    setUnsaved(id, dirty);
    return () => setUnsaved(id, false);
  }, [id, dirty]);

  useEffect(() => {
    const form = formRef.current;
    const s = store();
    if (!key) seen.current = null; // not ready (a load error, another record loading): start afresh after
    if (!key || !form || !s) return;
    // Read afresh for another key, or for the same form put back on the page (not when it was drawn again on
    // purpose with new values: a new `version`, e.g. Add lead filled from a file; those count as typed)
    const putBack = bound.current.form !== form && bound.current.version === opts.version;
    const first = seen.current !== key || putBack;
    seen.current = key;
    bound.current = { form, version: opts.version };
    if (first) {
      start.current = readFields(fieldsOf(form) as unknown as FieldLike[]);
      sent.current = null;
      setDirty(false); // another form (another record): nothing typed in it yet
    }
    const check = () => {
      const now = readFields(fieldsOf(form) as unknown as FieldLike[]);
      if (sameValue(now, start.current) || (sent.current && sameValue(now, sent.current))) {
        removeDraft(s, key);
        setDirty(false);
      } else {
        writeDraft(s, key, now, Date.now(), start.current ?? undefined);
        setDirty(true);
      }
    };
    // A reset changes the fields after its event. A check still waiting when this form is gone (another record, a
    // new form under the same component) is dropped: it would read the old fields and keep them as the new key's
    // draft (start and sent belong to the new form by then).
    let live = true;
    const later = () => window.setTimeout(() => { if (live) check(); }, 0);
    form.addEventListener('input', check);
    form.addEventListener('change', check);
    form.addEventListener('reset', later);
    if (first) {
      // Only what the person changed comes back when the form's start moved on since (drafts.ts mergeDraft)
      const saved = readSaved(s, key, hours, Date.now());
      const merged = saved && start.current ? mergeDraft(start.current, saved) : null;
      const back = merged && !sameValue(merged.value, start.current);
      if (back) fillFields(form, merged.value);
      setRestored(!!back);
      setChanged(!!back && merged.changed);
    } else check(); // drawn again with new values (filled from a file): they count as typed
    return () => {
      live = false;
      form.removeEventListener('input', check);
      form.removeEventListener('change', check);
      form.removeEventListener('reset', later);
    };
  }, [key, opts.version, formNow]); // eslint-disable-line react-hooks/exhaustive-deps

  const forget = () => {
    const s = store();
    if (key && s) removeDraft(s, key);
    setRestored(false);
    setChanged(false);
    setDirty(false);
  };

  return {
    restored,
    changed,
    dirty,
    discard: () => {
      forget();
      const form = formRef.current;
      if (form && start.current) fillFields(form, start.current);
    },
    clear: () => {
      forget();
      const form = formRef.current;
      sent.current = form ? readFields(fieldsOf(form) as unknown as FieldLike[]) : null;
      setUnsaved(id, false); // now, not after the next render: a move right after a save asks nothing
    },
  };
}
