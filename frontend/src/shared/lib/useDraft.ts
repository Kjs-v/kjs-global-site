'use client';
// Keeps a portal form's half-typed value in this browser and puts it back when the person comes back to the form
// (the rules are in drafts.ts). A form calls it once, with its own state:
//
//   const [form, setForm] = useState(EMPTY);
//   const draft = useDraft('new-lead', form, setForm);
//   ...on a successful send, and on Cancel: draft.clear()
//   <DraftNote draft={draft} />   (shared/ui/DraftNote: "Draft restored · Discard")
//
// An edit form names the record (`edit-user-${id}`) and passes `ready: false` until the record has loaded, so the
// draft goes over the loaded record, not under it.
import { useEffect, useContext, useRef, useState } from 'react';
import { MeContext } from './me';
import { FALLBACK_DRAFT_HOURS, draftKey, readDraft, removeDraft, restoredValue, sameValue, writeDraft } from './drafts';

export type Draft = {
  /** The form was filled in from a draft (show DraftNote). */
  restored: boolean;
  /** Something typed that isn't sent yet. */
  dirty: boolean;
  /** Throw the draft away and put the form back to how it started. */
  discard: () => void;
  /** Sent or cancelled: forget the draft (the form's value is left as it is). */
  clear: () => void;
};

const store = () => (typeof window === 'undefined' ? null : window.localStorage);
const NOTHING = Symbol('nothing'); // "no value yet" (a form's value may itself be null or '')

export function useDraft<T>(name: string, value: T, setValue: (v: T) => void, opts: { ready?: boolean } = {}): Draft {
  const me = useContext(MeContext);
  const ready = opts.ready ?? true;
  const key = me && ready ? draftKey(me.id, name) : null;
  const hours = me?.draft_hours ?? FALLBACK_DRAFT_HOURS;

  // For this key: the form's value before any typing (or the loaded record), and the value at the last clear
  // (a form left filled in after sending is not a draft)
  const [base, setBase] = useState<{ key: string; start: T } | null>(null);
  const [sent, setSent] = useState<T | typeof NOTHING>(NOTHING);
  const [restored, setRestored] = useState(false);
  const touched = useRef(false); // a draft was written since the start or the last clear
  const loaded = base !== null && base.key === key;
  const clean = (v: T) => !loaded || sameValue(v, base.start) || (sent !== NOTHING && sameValue(v, sent));

  // Read the draft once per form (and again if the form's name changes: another record). localStorage exists only
  // in the browser, so this can only happen after the first render.
  useEffect(() => {
    if (!key || base?.key === key) return;
    touched.current = false;
    const s = store();
    const saved = s ? readDraft<unknown>(s, key, hours, Date.now()) : null;
    const back = saved === null ? value : restoredValue(value, saved);
    /* eslint-disable react-hooks/set-state-in-effect */
    setBase({ key, start: value });
    setSent(NOTHING);
    setRestored(!sameValue(back, value));
    if (!sameValue(back, value)) setValue(back);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  // Keep each change. Back to how it started, or to what was sent: nothing to keep.
  useEffect(() => {
    const s = store();
    if (!key || !loaded || !s) return;
    if (clean(value)) {
      if (touched.current) removeDraft(s, key);
      touched.current = false;
      return;
    }
    touched.current = true;
    writeDraft(s, key, value, Date.now());
  }, [key, loaded, value]); // eslint-disable-line react-hooks/exhaustive-deps

  const forget = () => {
    const s = store();
    if (key && s) removeDraft(s, key);
    touched.current = false;
    setRestored(false);
  };

  return {
    restored,
    dirty: loaded && !clean(value),
    discard: () => {
      forget();
      if (loaded) setValue(base.start);
    },
    clear: () => {
      forget();
      setSent(value);
    },
  };
}
