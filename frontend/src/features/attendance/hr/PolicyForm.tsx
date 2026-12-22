'use client';
// A new policy version of a leave type, in three steps on one page. The rule is said in words and drawn as a year while HR
// picks. It starts from the last one's choices, except how many days: nothing is guessed.
import { useId, useState } from 'react';
import { api } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import { useToast } from '@/shared/ui/Toast';
import { Button, Segmented, Switch } from '@/shared/ui/ui';
import type { Policy } from './api';
import { EVERY, MONTHS, UNUSED, bodyOf, missing, nDays, newDraft, policyText, ruleOf, times, yearTotal, type Draft } from './policy';
import { MonthStrip, YearEnd } from './PolicyYear';

type Set = (change: Partial<Draft>) => void;

export default function PolicyForm({ typeId, typeName, who, last, onSaved, onCancel }: {
  typeId: number; typeName: string; who: string; last?: Policy; onSaved: () => void; onCancel: () => void;
}) {
  const toast = useToast();
  const [d, setDraft] = useState<Draft>(() => newDraft(last));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const set: Set = (change) => { setErr(''); setDraft((old) => ({ ...old, ...change })); };
  const todo = missing(d);
  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (todo) return setErr(todo);
    setBusy(true);
    setErr('');
    try {
      await api(`/leave/types/${typeId}/policies`, { method: 'POST', body: bodyOf(d) });
      toast('Policy saved');
      onSaved();
    } catch (x) {
      setErr(errorText(x, 'Could not save.'));
      setBusy(false);
    }
  }
  return (
    <form onSubmit={send} aria-label={`New policy for ${typeName}`} className="space-y-6 rounded-2xl border border-portal-line bg-portal-card p-4 sm:p-5">
      <Step n={1} title="How do the days come?"><Comes d={d} set={set} /></Step>
      <Step n={2} title="What happens to unused days at the end of the year?"><Left d={d} set={set} /></Step>
      <Step n={3} title="Who gets it, and from when?">
        <p className="text-sm text-portal-text">For {who}. To change that, use Edit on the leave type.</p>
        <Field label="This policy starts on"><input type="date" required value={d.effective_from} onChange={(e) => set({ effective_from: e.target.value })} className="input" /></Field>
        <div className="flex flex-col items-start gap-3">
          {d.every !== 'days' && <Switch showLabel label="Someone who joins midway gets a share, not the whole period" checked={d.prorate} onChange={(prorate) => set({ prorate })} />}
          <Switch showLabel label="HR may give an advance when the balance is too low" checked={d.advance} onChange={(advance) => set({ advance })} />
          {(d.unused === 'expire' || d.unused === 'encash') && (
            <Switch showLabel label="Days that would end may first pay back an advance for leave in the next year" checked={d.next_year} onChange={(next_year) => set({ next_year })} />
          )}
        </div>
      </Step>
      <section aria-live="polite" aria-label="The rule so far" className="space-y-4 rounded-xl border border-portal-gold/60 bg-portal-gold/10 p-4">
        {todo ? <p className="text-sm text-portal-text">{todo} Then you see the whole year here.</p> : (
          <>
            <p className="font-semibold text-portal-ink">{policyText(ruleOf(d))}</p>
            <MonthStrip rule={ruleOf(d)} />
            <YearEnd rule={ruleOf(d)} />
          </>
        )}
      </section>
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      <div className="flex gap-2"><Button type="submit" variant="primary" disabled={busy}>Save policy</Button><Button onClick={onCancel}>Cancel</Button></div>
    </form>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-3">
      <h3 className="flex items-center gap-2.5 font-bold text-portal-ink">
        <span aria-hidden className="grid h-7 w-7 flex-none place-items-center rounded-full bg-portal-navy text-sm text-white">{n}</span>{title}
      </h3>
      <div className="space-y-4 sm:pl-9">{children}</div>
    </section>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block w-fit"><span className="label">{label}</span>{children}</label>;
}

/** One choice out of a few, as cards. Real radio buttons underneath: arrow keys and screen readers work as always. */
function Cards<K extends string>({ label, options, value, onPick, wide = false }: {
  label: string; options: { key: K; title: string; hint: string }[]; value: K | ''; onPick: (key: K) => void; wide?: boolean;
}) {
  const name = useId();
  return (
    <fieldset>
      <legend className="sr-only">{label}</legend>
      <div className={`grid gap-2.5 sm:grid-cols-2 ${wide ? 'xl:grid-cols-4' : 'xl:grid-cols-3'}`}>
        {options.map((o) => {
          const on = o.key === value;
          return (
            <label key={o.key} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition motion-reduce:transition-none focus-within:ring-4 focus-within:ring-portal-gold/30 ${on ? 'border-portal-gold bg-portal-gold/10' : 'border-portal-line hover:border-slate-400'}`}>
              <input type="radio" name={name} value={o.key} checked={on} onChange={() => onPick(o.key)} className="sr-only" />
              <span aria-hidden className={`mt-0.5 grid h-5 w-5 flex-none place-items-center rounded-full border-2 ${on ? 'border-portal-gold' : 'border-slate-300'}`}>
                {on && <span className="h-2.5 w-2.5 rounded-full bg-portal-gold" />}
              </span>
              <span><b className="block text-sm text-portal-ink">{o.title}</b><span className="text-[13px] text-portal-muted">{o.hint}</span></span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

function Num({ value, onChange, label, step = '0.01', max = 999, min = 0, hint }: {
  value: string; onChange: (v: string) => void; label: string; step?: string; max?: number; min?: number; hint?: string;
}) {
  return <Field label={label}><input type="number" min={min} max={max} step={step} value={value} placeholder={hint} onChange={(e) => onChange(e.target.value)} className="input w-40" /></Field>;
}

function Comes({ d, set }: { d: Draft; set: Set }) {
  const byDays = d.every === 'days';
  const toggle = (m: number) => set({ months: d.months.includes(m) ? d.months.filter((x) => x !== m) : [...d.months, m] });
  return (
    <>
      <Cards label="How often days come" options={EVERY} value={d.every} onPick={(every) => set({ every })} />
      {d.every === 'custom' && (
        <fieldset><legend className="label">Which months</legend>
          <div className="flex flex-wrap gap-2">
            {MONTHS.map((m, i) => (
              <button key={m} type="button" aria-pressed={d.months.includes(i + 1)} aria-label={m} onClick={() => toggle(i + 1)}
                className={`min-h-9 rounded-lg border px-3 text-sm font-medium focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-portal-gold/30 ${d.months.includes(i + 1) ? 'border-portal-gold bg-portal-gold/15 text-portal-ink' : 'border-portal-line text-portal-text'}`}>{m.slice(0, 3)}</button>
            ))}
          </div>
        </fieldset>
      )}
      {d.every && (
        <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
          <Num label={byDays ? 'Days given' : 'How many days'} value={d.days} onChange={(days) => set({ days })} />
          {byDays
            ? <Num label="For every how many days" step="1" min={1} max={365} value={d.every_days} onChange={(every_days) => set({ every_days })} />
            : <Segmented label="The number is for" value={d.per} onChange={(per) => set({ per })} options={[{ key: 'time', label: 'each time' }, { key: 'year', label: 'a whole year' }]} />}
          {d.days !== '' && times(d) > 0 && <p className="pb-2 text-sm font-semibold text-portal-ink">= {nDays(yearTotal(d))} a year</p>}
        </div>
      )}
      <div className="flex flex-wrap items-end gap-x-4 gap-y-3">
        <div><span className="label">They are given</span>
          <Segmented label="They are given" value={d.timing} onChange={(timing) => set({ timing })} options={[{ key: 'upfront' as Draft['timing'], label: 'at the start' }, { key: 'accrued', label: 'at the end, once earned' }]} />
        </div>
        <Field label="The leave year starts in">
          <select value={d.start} onChange={(e) => set({ start: e.target.value })} className="input"><option value="">Pick…</option>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select>
        </Field>
      </div>
      {byDays && <p className="text-[13px] text-portal-muted">Plain days on the calendar, not days worked. Counted from the first day of the leave year, or from the day someone joined. Days left over at its end that don&apos;t fill a round give nothing.</p>}
    </>
  );
}

function Left({ d, set }: { d: Draft; set: Set }) {
  const carries = d.unused === 'carry' || d.unused === 'mix';
  const cash = d.unused === 'encash' || d.unused === 'mix';
  return (
    <>
      <Cards wide label="Unused days" options={UNUSED} value={d.unused} onPick={(unused) => set({ unused })} />
      {(carries || cash) && (
        <div className="flex flex-wrap items-end gap-4">
          {carries && <Num label="Carry on at most" hint={d.unused === 'mix' ? '' : 'no limit'} value={d.carry_limit} onChange={(carry_limit) => set({ carry_limit })} />}
          {carries && <Num label="Usable for (months)" hint="no end" step="1" min={1} max={60} value={d.carry_months} onChange={(carry_months) => set({ carry_months })} />}
          {cash && <Num label="Encash at most" hint="no limit" value={d.encash_limit} onChange={(encash_limit) => set({ encash_limit })} />}
        </div>
      )}
    </>
  );
}
