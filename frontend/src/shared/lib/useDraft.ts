'use client';
// Keeps a portal form's half-typed value in this browser and puts it back when the person comes back to the form
// (the rules are in drafts.ts). A form calls it once, with its own state:
//
//   const [form, setForm] = useState(EMPTY);
//   const draft = useDraft('new-lead', form, setForm);
//   ...on a successful send, and on Cancel: draft.clear()
//   <DraftNote draft={draft} />   (shared/ui/DraftNote: "Draft restored · Discard")
//
// An edit form names the record (`edit-user-${id}`) and passes `ready` = "the record is ALREADY in my form state"
// (not just "the record has arrived"): the value on that render is taken as the start, and the draft goes over it.
//   Right: const [form, setForm] = useState<Form | null>(null); ...setForm(toForm(record));
//          useDraft(`edit-user-${id}`, form, setForm, { ready: form !== null })
//   Wrong: ready: !!record while an effect copies the record into the form one render later: the record would look
//          like typing (kept as a draft) and could overwrite a real draft.
// While another record loads (same form, new id), `ready` must be false again.
import { useEffect, useContext, useId, useRef, useState } from 'react';
import { MeContext } from './me';
import { setUnsaved } from './leave-guard';
import { FALLBACK_DRAFT_HOURS, draftKey, draftStore, mergeDraft, readSaved, removeDraft, sameValue, writeDraft } from './drafts';

export type Draft = {
  /** The form was filled in from a draft (show DraftNote). */
  restored: boolean;
  /** ...and the form's data changed since the draft was typed: only the fields the person changed came back. */
  changed: boolean;
  /** Something typed that isn't sent yet. */
  dirty: boolean;
  /** Throw the draft away and put the form back to how it started. */
  discard: () => void;
  /** Sent or cancelled: forget the draft (the form's value is left as it is). */
  clear: () => void;
};

const store = draftStore; // null when the browser blocks storage: no drafts, nothing breaks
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
  const [changed, setChanged] = useState(false);
  const touched = useRef(false); // a draft was written since the start or the last clear
  const loaded = base !== null && base.key === key;
  const clean = (v: T) => !loaded || sameValue(v, base.start) || (sent !== NOTHING && sameValue(v, sent));

  // Read the draft once per form (and again if the form's name changes: another record). localStorage exists only
  // in the browser, so this can only happen after the first render.
  useEffect(() => {
    // Not ready (an edit form closed): forget the start, so opening it again starts from the record as it is then
    /* eslint-disable react-hooks/set-state-in-effect */
    if (!key) {
      setBase(null);
      return;
    }
    if (base?.key === key) return;
    touched.current = false;
    const s = store();
    const saved = s ? readSaved(s, key, hours, Date.now()) : null;
    const merged = saved ? mergeDraft(value, saved) : null;
    const back = merged ? merged.value : value;
    setBase({ key, start: value });
    setSent(NOTHING);
    setRestored(!sameValue(back, value));
    setChanged(!!merged?.changed && !sameValue(back, value));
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
    writeDraft(s, key, value, Date.now(), base?.start);
  }, [key, loaded, value]); // eslint-disable-line react-hooks/exhaustive-deps

  // Something typed and not sent: the portal asks before leaving the page (leave-guard.ts)
  const id = useId();
  const dirty = loaded && !clean(value);
  useEffect(() => {
    setUnsaved(id, dirty);
    return () => setUnsaved(id, false);
  }, [id, dirty]);

  const forget = () => {
    const s = store();
    if (key && s) removeDraft(s, key);
    touched.current = false;
    setRestored(false);
    setChanged(false);
  };

  return {
    restored,
    changed,
    dirty,
    discard: () => {
      forget();
      if (loaded) setValue(base.start);
    },
    clear: () => {
      forget();
      setSent(value);
      setUnsaved(id, false); // now, not after the next render: a move right after a save asks nothing
    },
  };
}

/** For a form's Close / Cancel that sits outside the form itself (it closes the form from its parent): forget that
 *  form's draft by name. */
export function useForgetDraft(): (name: string) => void {
  const me = useContext(MeContext);
  return (name) => {
    const s = store();
    if (me && s) removeDraft(s, draftKey(me.id, name));
  };
}
