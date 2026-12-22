'use client';
// + Add lead (Leads page drawer): a lead staff type in themselves (a call, a fair, a walk-in). Theirs from the start,
// unless the buyer is already with a colleague: then it goes to them (one buyer, one person) and the form says so.
// "Fill from file" reads an Excel / CSV file into the form (nothing is saved until Save is clicked).
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { uploadFiles } from '@/shared/ui/FileList';
import { Icon } from '@/shared/ui/icons';
import ExtraColumns, { extraColumns, pickExtra, type ExtraDecision } from './ExtraColumns';
import { useRef, useState } from 'react';
import { Msg } from '@/shared/ui/ui';
import { PhoneInput } from '@/shared/ui/CountryPicker';
import { api, upload } from '@/shared/lib/api';
import { useLoad } from '@/shared/lib/use-load';
import { useMe } from '@/shared/lib/me';
import { filledCount } from './filled';
import { type Lead } from './api';
import { type Category } from '@/features/catalogue/api';
import LoadError, { errorText } from '@/shared/ui/LoadError';
import Spinner from '@/shared/ui/Spinner';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';

const BUYER_TYPES = ['Distributor', 'Retailer', 'Importer', 'Brand (private label)', 'Other']; // same list in lead_reader.py
const NOT_SPECIFIED = 'Not specified'; // shown in a field the file didn't have; saved as empty

type Fields = Record<'name' | 'company' | 'email' | 'phone' | 'country' | 'buyer_type' | 'category_slug' | 'quantity' | 'message', string>;
type FileLead = { fields: Fields; extra: Record<string, string> };
type SamePerson = { count: number; lead_id: number | null };

export default function AddLead({ onSaved }: { onSaved: () => void }) {
  const router = useRouter();
  const minFields = useMe().limits?.lead_min_fields ?? 2;
  const form = useRef<HTMLFormElement>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  // Two separate lists, so neither can wipe the other: the file the form was filled from (one at most:
  // filling from another file replaces it) and the extra files picked in the Files box
  const [sourceFile, setSourceFile] = useState<File | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [savedId, setSavedId] = useState<number | null>(null); // saved, but a file failed: show the way to the lead
  // Filled from a file: the form is drawn again (new key) with these values; empty ones say "Not specified"
  const [fill, setFill] = useState<FileLead | null>(null);
  const [fillKey, setFillKey] = useState(0);
  // File columns we have no field for: the pop-up asks Add / Reject for each (null = still to ask)
  const [decision, setDecision] = useState<ExtraDecision | null>(null);
  const [asking, setAsking] = useState(false);
  const [same, setSame] = useState<SamePerson | null>(null); // this person already has leads: asked before saving
  // "Save as a new enquiry" approves this phone + email only: change either and the check runs again
  const sameOk = useRef<string | null>(null);
  const sameAsked = useRef('');
  const [reading, setReading] = useState(false); // a file is being read: Save waits, so the two never mix
  const { data: catList, error: loadErr, load: loadCats } = useLoad<Category[]>('/public/categories'); // null: still loading
  const cats = catList ?? [];
  // What was typed is kept for draft_hours (not the files). Filled from a file: the form is drawn again (fillKey),
  // and the file's values count as typed. The "Interested in" list waits for its options, or its value would be lost.
  // Until then the fields are locked: anything typed earlier would count as the form's start (never kept) and an
  // older draft could write over it.
  const loading = catList === null && loadErr == null;
  const typed = useFormDraft('new-lead', form, { version: fillKey, ready: !loading });
  // Discard also lets go of a file the form was filled from (its note and the file kept for the lead)
  const draft = { ...typed, discard: () => {
    typed.discard();
    if (!fill) return;
    setFill(null); setDecision(null); setAsking(false); setSourceFile(null); setFillKey((k) => k + 1);
  } };

  function applyFileLead(lead: FileLead, source: File) {
    setFill(lead);
    setDecision(null);
    setAsking(Object.keys(lead.extra).length > 0);
    setFillKey((k) => k + 1);
    setSame(null);
    sameOk.current = null;
    setSourceFile(source); // kept on the lead too; a new file replaces the old one
  }

  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || reading) return; // Enter pressed while a file is still being read
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
    const who = `${(f.phone ?? '').trim()}|${(f.email ?? '').trim().toLowerCase()}`;
    // No field is a must, but a lead with next to nothing on it is no use to anyone
    if (filledCount(f) < minFields) {
      setSame(null);
      setMsg({ ok: false, text: `Please fill at least ${minFields} field${minFields === 1 ? '' : 's'}.` });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      // Same phone or email as an existing lead: ask first, so nobody adds the same buyer twice by mistake
      if (sameOk.current !== who) {
        const q = new URLSearchParams({ phone: f.phone ?? '', email: f.email ?? '' });
        const found = await api<SamePerson>(`/employee/leads/same-person?${q}`);
        if (found.count > 0) {
          sameAsked.current = who;
          setSame(found);
          setBusy(false);
          return;
        }
      }
      const lead = await api<Lead>('/employee/leads', {
        method: 'POST',
        body: {
          ...f, email: f.email || null, category_slug: f.category_slug || null,
          extra: pickExtra(fill?.extra ?? {}, decision), extra_rejected: decision?.rejected ?? [],
        },
      });
      // Files go after the lead exists (they hang on its id). A failed file doesn't undo the lead:
      // we say which ones failed and the lead's Files tab takes them again.
      draft.clear(); // the lead is saved: the draft is done with, whatever happens to the files
      const failed = await uploadFiles('lead', String(lead.id), sourceFile ? [sourceFile, ...files] : files);
      if (failed.length) {
        setSavedId(lead.id);
        onSaved(); // the lead is in the list now, so nobody adds it a second time
        setMsg({ ok: false, text: `Lead saved, but some files did not upload. ${failed.join(' ')}` });
        setBusy(false);
        return;
      }
      if (lead.moved_to) {
        // One buyer, one person: this buyer is with a colleague, so the lead went to them (it isn't ours to open),
        // and its files (allowed: we typed it in). The form empties for the next one; no "Open the lead" button.
        onSaved();
        setFiles([]); setSourceFile(null); setFill(null); setFillKey((k) => k + 1);
        setMsg({ ok: true, text: `Saved. This buyer is already with ${lead.moved_to}, so the lead went to them.` });
        setBusy(false);
        return;
      }
      router.push(`/employee/contacts/${lead.id}`); // straight to the new lead, ready to work on
    } catch (err) {
      setMsg({ ok: false, text: errorText(err, 'Could not save the lead.') });
      setBusy(false);
    }
  }

  const v = (k: keyof Fields) => fill?.fields[k] ?? '';
  const ph = (k: keyof Fields, normal?: string) => (fill && !fill.fields[k] ? NOT_SPECIFIED : normal);
  const extra = Object.keys(fill?.extra ?? {});
  const kept = pickExtra(fill?.extra ?? {}, decision);

  return (
    <div className="card space-y-4 p-5">
      {loadErr != null && <LoadError error={loadErr} onRetry={loadCats} />}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">New internal lead</h2>
        {savedId == null && <FillFromFile onPick={applyFileLead} disabled={busy || loading} onReading={setReading} />}
      </div>
      {asking && fill && (
        <ExtraColumns columns={extraColumns([fill])} onDone={(d) => { setDecision(d); setAsking(false); }} />
      )}
      {fill && (
        <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
          Filled from the file. Please check every field before saving. Fields the file didn&apos;t have say &quot;{NOT_SPECIFIED}&quot;.
          {extra.length > 0 && decision && (
            <div className="mt-2 space-y-1">
              {Object.keys(kept).length > 0 && (
                <p><b>Extra Info</b> (saved with the lead): {Object.entries(kept).map(([k, val]) => `${k}: ${val}`).join(' · ')}</p>
              )}
              {decision.rejected.length > 0 && <p><b>Not saved</b>: {decision.rejected.join(', ')}</p>}
              <button type="button" className="text-xs underline" onClick={() => setAsking(true)} disabled={busy}>Change</button>
            </div>
          )}
        </div>
      )}
      <DraftNote draft={draft} />
      <p className="text-sm text-slate-500">Fill what you know: at least {minFields} field{minFields === 1 ? '' : 's'}.</p>
      <form method="post" key={fillKey} ref={form} onSubmit={save} className="space-y-4">
        <fieldset disabled={loading} aria-busy={loading} className="min-w-0 space-y-4 border-0 p-0">
        <div className="grid gap-3 sm:grid-cols-2">
          <div><label className="label" htmlFor="il-name">Name</label><input id="il-name" name="name" maxLength={120} className="input" defaultValue={v('name')} placeholder={ph('name')} /></div>
          <div><label className="label" htmlFor="il-company">Company</label><input id="il-company" name="company" maxLength={200} className="input" defaultValue={v('company')} placeholder={ph('company')} /></div>
          <div><label className="label" htmlFor="il-phone">Phone / WhatsApp</label><PhoneInput id="il-phone" required={false} maxLength={30} defaultValue={v('phone')} placeholder={ph('phone', 'Phone / WhatsApp')} /></div>
          <div><label className="label" htmlFor="il-email">Email</label><input id="il-email" name="email" type="email" maxLength={255} className="input" defaultValue={v('email')} placeholder={ph('email')} /></div>
          <div><label className="label" htmlFor="il-country">Country</label><input id="il-country" name="country" maxLength={80} className="input" defaultValue={v('country')} placeholder={ph('country')} /></div>
          <div>
            <label className="label" htmlFor="il-type">Buyer type</label>
            <select id="il-type" name="buyer_type" className="input" defaultValue={v('buyer_type')}>
              <option value="">{ph('buyer_type', 'Select an option')}</option>
              {BUYER_TYPES.map((t) => <option key={t}>{t}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="il-cat">Interested in</label>
            <select id="il-cat" name="category_slug" className="input" defaultValue={v('category_slug')}>
              <option value="">{ph('category_slug', 'Select an option')}</option>
              {cats.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
            </select>
          </div>
          <div><label className="label" htmlFor="il-qty">Quantity</label><input id="il-qty" name="quantity" maxLength={120} placeholder={ph('quantity', 'e.g. 2 tonnes a month')} className="input" defaultValue={v('quantity')} /></div>
        </div>
        <div><label className="label" htmlFor="il-msg">What they need</label><textarea id="il-msg" name="message" maxLength={4000} rows={3} className="input" defaultValue={v('message')} placeholder={ph('message')} /></div>
        </fieldset>
        <div>
          <span className="label">Files</span>
          {sourceFile && savedId == null && (
            <p className="mb-1 truncate text-sm text-slate-600">From file: <b>{sourceFile.name}</b> (will be attached to the lead)</p>
          )}
          {/* The browser's own file button looks out of place, so it is hidden and this box opens it.
              No `name`: the files are sent after the lead is saved, not with the form. */}
          {/* Once the lead is saved, this form can't send files any more: more go in the lead's Files tab. */}
          <label htmlFor="il-files" aria-disabled={savedId != null}
            className="flex cursor-pointer aria-disabled:cursor-not-allowed aria-disabled:opacity-60 items-center gap-3 rounded-lg border border-dashed border-slate-300 bg-white px-4 py-3 text-sm text-slate-500 hover:border-slate-400 hover:bg-slate-50 focus-within:ring-2 focus-within:ring-orange-300">
            <Icon name="file" className="h-5 w-5 shrink-0 text-slate-400" />
            <span className="min-w-0 flex-1 truncate">
              {savedId != null ? "Add the missing files from the lead's Files tab."
                : files.length ? files.map((f) => f.name).join(', ') : 'Add visiting cards, price lists, photos…'}
            </span>
            {savedId == null && <span className="shrink-0 rounded-md border border-slate-300 bg-white px-3 py-1 font-medium text-slate-700">
              {files.length ? `${files.length} chosen · Change` : 'Choose files'}
            </span>}
            <input id="il-files" type="file" multiple className="sr-only" disabled={savedId != null}
              onChange={(e) => setFiles(Array.from(e.target.files ?? []))} />
          </label>
        </div>
        {same && same.count > 0 && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm">
            <p>This person already has {same.count} lead{same.count > 1 ? 's' : ''} (same phone or email).</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {same.lead_id != null && <Link href={`/employee/contacts/${same.lead_id}`} className="btn-ghost py-1">Open the existing lead</Link>}
              <button type="button" className="btn-dark py-1" onClick={() => { sameOk.current = sameAsked.current; setSame(null); form.current?.requestSubmit(); }}>
                Save as a new enquiry
              </button>
            </div>
          </div>
        )}
        <Msg msg={msg} />
        {savedId != null
          ? <Link href={`/employee/contacts/${savedId}`} className="btn-dark inline-block">Open the lead</Link>
          : <button disabled={busy || reading || asking || loading} className="btn-dark">{(busy || reading) && <Spinner />}{busy ? 'Saving…' : reading ? 'Reading the file…' : 'Save lead'}</button>}
      </form>
    </div>
  );
}

/** "Fill from file": reads an Excel / CSV file on the server and hands back one lead (the person picks
 *  the row when the file has several). Nothing is saved here. */
function FillFromFile({ onPick, disabled, onReading }: {
  onPick: (lead: FileLead, source: File) => void;
  disabled: boolean; // the lead is being saved: no reading or picking now
  onReading: (reading: boolean) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [reading, setReadingHere] = useState(false);
  const setReading = (r: boolean) => { setReadingHere(r); onReading(r); };
  const [err, setErr] = useState('');
  const [choice, setChoice] = useState<{ leads: FileLead[]; more: boolean; file: File } | null>(null);

  async function read(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setReading(true);
    setErr('');
    setChoice(null);
    try {
      const form = new FormData();
      form.set('file', file);
      const r = await upload<{ leads: FileLead[]; more_rows: boolean }>('/employee/leads/read-file', form);
      if (r.leads.length === 1) onPick(r.leads[0], file);
      else setChoice({ leads: r.leads, more: r.more_rows, file });
    } catch (x) {
      setErr(errorText(x, 'Could not read the file.'));
    } finally {
      setReading(false);
      if (input.current) input.current.value = ''; // the same file can be picked again
    }
  }

  return (
    <div className="space-y-2 text-right">
      <label className={`btn-ghost cursor-pointer py-1 ${reading || disabled ? 'opacity-50' : ''}`}>
        {reading && <Spinner />}{reading ? 'Reading…' : 'Fill from Excel / CSV'}
        <input ref={input} type="file" accept=".xlsx,.csv" className="sr-only" onChange={read} disabled={reading || disabled} />
      </label>
      {err && <p className="text-sm text-red-700">{err}</p>}
      {choice && (
        <div className="rounded-lg border bg-white p-2 text-left text-sm">
          <p className="mb-1 font-medium">This file has {choice.leads.length}{choice.more ? '+' : ''} rows. Pick the lead to fill in:</p>
          {choice.more && <p className="mb-1 text-xs text-slate-500">Only the first {choice.leads.length} rows are shown.</p>}
          <ul className="max-h-60 divide-y overflow-auto">
            {choice.leads.map((l, i) => (
              <li key={i}>
                <button type="button" disabled={disabled} className="w-full px-2 py-1.5 text-left hover:bg-slate-50 disabled:opacity-50"
                  onClick={() => { onPick(l, choice.file); setChoice(null); }}>
                  {[l.fields.name, l.fields.company, l.fields.phone].filter(Boolean).join(' · ') || `Row ${i + 2}`}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
