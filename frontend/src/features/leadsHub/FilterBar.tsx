'use client';
// The Leads page's one filter bar: search, state and "More filters" (a small panel with the rest). Every filter in
// use shows as a chip with an ×, plus "Clear all". The page keeps the filters in its address.
import { useEffect, useState } from 'react';
import type { Category } from '@/features/catalogue/api';
import type { Outcome } from '@/features/leads/outcomes';
import { type HubFilters, type HubPerson, MORE, moreInUse, NO_FILTERS } from './api';

const STATES: [string, string][] = [['', 'Any state'], ['unassigned', 'Unassigned'], ['assigned', 'With someone'], ['closed', 'Closed']];
// Staff: "Only mine" is buyers with an enquiry of theirs (person = me), not "held by anyone"
const STAFF_SHOW: [string, string][] = [['', 'Mine and unassigned'], ['mine', 'Only mine'], ['unassigned', 'Only unassigned'], ['closed', 'Closed']];

export default function FilterBar({ f, set, setMany, clear, cats, countries, people, outcomes, staff, records, meId }: {
  f: HubFilters; set: (k: keyof HubFilters, v: string) => void; setMany: (v: Partial<HubFilters>) => void; clear: () => void;
  meId: number;
  cats: Category[]; countries: string[]; people: HubPerson[]; outcomes: Outcome[];
  staff: boolean; // no "with" filter and no records: they see their own + unassigned buyers
  records: boolean; // the Kind filter (imported records) only for someone who sees them
}) {
  const [open, setOpen] = useState(false);
  // The search box types into its own state and reaches the address after a short pause: typed straight into the
  // address, a fast typist loses letters (the address updates later than the next key) and every key loads the list
  const [text, setText] = useState(f.q);
  const [seen, setSeen] = useState(f.q);
  if (f.q !== seen) { setSeen(f.q); setText(f.q); } // changed from outside (Clear all, Back): show it
  useEffect(() => {
    if (text === f.q) return;
    const t = setTimeout(() => set('q', text), 350);
    return () => clearTimeout(t);
  }, [text, f.q, set]);
  const n = moreInUse(f);
  const outcomeLabel = (k: string) => outcomes.find((o) => o.key === k)?.label ?? k.replace(/_/g, ' ');
  // The chips: what each filter in use says, in words
  const chips: [keyof HubFilters, string][] = [];
  for (const k of MORE) {
    const v = f[k];
    if (v === NO_FILTERS[k] || (staff && k === 'person')) continue; // staff: "Only mine" is in the Show box
    if (k === 'category') chips.push([k, `Category: ${cats.find((c) => c.slug === v)?.name ?? v}`]);
    else if (k === 'country') chips.push([k, `Country: ${v}`]);
    else if (k === 'person') chips.push([k, `With: ${people.find((p) => String(p.id) === v)?.name ?? 'someone'}`]);
    else if (k === 'result') chips.push([k, v === '' ? 'No result yet' : `Result: ${outcomeLabel(v)}`]);
    else if (k === 'date_from') chips.push([k, `From ${v}`]);
    else if (k === 'date_to') chips.push([k, `To ${v}`]);
    else if (k === 'kind') chips.push([k, v === 'lead' ? 'Enquiries only' : 'Imported records only']);
    else if (k === 'order') chips.push([k, 'Oldest first']);
  }
  const used = chips.length > 0 || f.q !== '' || f.state !== '';
  const field = 'flex flex-col gap-1 text-xs font-semibold text-slate-600';
  return (
    <div className="space-y-3 p-3 sm:p-4">
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex min-w-[12rem] flex-1 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3">
          <svg aria-hidden viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-slate-500" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <input type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={100}
            placeholder="Search name, company, email, phone" aria-label="Search" className="h-10 w-full bg-transparent text-sm outline-none" />
        </label>
        {staff ? (
          <select value={f.person === String(meId) ? 'mine' : f.state} aria-label="Show" className="input h-10 w-auto"
            onChange={(e) => setMany(e.target.value === 'mine' ? { person: String(meId), state: '' } : { person: '', state: e.target.value })}>
            {STAFF_SHOW.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        ) : (
          <select value={f.state} onChange={(e) => set('state', e.target.value)} className="input h-10 w-auto" aria-label="State">
            {STATES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        )}
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="btn-ghost flex h-10 items-center gap-2">
          More filters
          {n > 0 && <span className="rounded-full bg-ink px-1.5 text-xs font-bold text-white">{n}</span>}
        </button>
      </div>
      {open && (
        <div className="grid gap-3 rounded-lg bg-slate-50 p-3 sm:grid-cols-2 lg:grid-cols-4">
          <label className={field}>Category
            <select value={f.category} onChange={(e) => set('category', e.target.value)} className="input">
              <option value="">Any category</option>{cats.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
            </select>
          </label>
          <label className={field}>Country
            <select value={f.country} onChange={(e) => set('country', e.target.value)} className="input">
              <option value="">Any country</option>{countries.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          {!staff && people.length > 0 && (
            <label className={field}>With
              <select value={f.person} onChange={(e) => set('person', e.target.value)} className="input">
                <option value="">Anyone</option>{people.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
          )}
          <label className={field}>Result
            <select value={f.result} onChange={(e) => set('result', e.target.value)} className="input">
              <option value="*">Any result</option><option value="">No result yet</option>
              {outcomes.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
            </select>
          </label>
          <label className={field}>Added from
            <input type="date" value={f.date_from} onChange={(e) => set('date_from', e.target.value)} className="input" />
          </label>
          <label className={field}>Added to
            <input type="date" value={f.date_to} onChange={(e) => set('date_to', e.target.value)} className="input" />
          </label>
          {records && (
            <label className={field}>Kind
              <select value={f.kind} onChange={(e) => set('kind', e.target.value)} className="input">
                <option value="">Enquiries and records</option><option value="lead">Enquiries only</option><option value="record">Imported records only</option>
              </select>
            </label>
          )}
          <label className={field}>Order
            <select value={f.order} onChange={(e) => set('order', e.target.value)} className="input">
              <option value="new">Newest first</option><option value="old">Oldest first</option>
            </select>
          </label>
        </div>
      )}
      {used && (
        <div className="flex flex-wrap items-center gap-2">
          {chips.map(([k, label]) => (
            <span key={k} className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 py-1 pl-3 pr-1 text-sm">
              {label}
              <button type="button" onClick={() => set(k, NO_FILTERS[k])} aria-label={`Remove ${label}`}
                className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-200 hover:bg-slate-300"><span aria-hidden>×</span></button>
            </span>
          ))}
          <button type="button" onClick={clear} className="text-sm font-semibold text-slate-600 underline">Clear all</button>
        </div>
      )}
    </div>
  );
}
