'use client';
// Admin > Website > Hero: the numbers in the home page's numbers section ("400+ tons per day"). None switched on: the
// section isn't shown. (The banner slides went at go-live, D10: the new home page has its own hero.)
import { useRef, useState } from 'react';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { Msg, Pill } from '@/shared/ui/ui';
import { useToast } from '@/shared/ui/Toast';
import Loading from '@/shared/ui/Loading';
import LoadError from '@/shared/ui/LoadError';
import { api, ApiFailure } from '@/shared/lib/api';
import { useLoad } from '@/shared/lib/use-load';
import { type AdminHero, type AdminHeroStat } from './api';

const fail = (e: unknown, fallback: string) => (e instanceof ApiFailure ? e.message : fallback);

export default function HeroAdmin() {
  const { data: data, error: loadErr, load } = useLoad<AdminHero>('/content/hero');

  if (loadErr) return <LoadError error={loadErr} onRetry={load} />;
  if (!data) return <Loading />;
  return (
    <div className="space-y-6">
      <Stats hero={data} onChange={load} />
    </div>
  );
}

function Stats({ hero, onChange }: { hero: AdminHero; onChange: () => void }) {
  const toast = useToast();
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [adding, setAdding] = useState(false);
  const active = hero.stats.filter((s) => s.is_active).length;
  const formEl = useRef<HTMLFormElement>(null);
  const draft = useFormDraft('hero-number', formEl, { skip: ['sort_order'] }); // a number typed and left: kept for draft_hours

  async function add(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (adding) return; // a double click must not save the number twice
    setAdding(true);
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
    try {
      await api('/content/hero/stats', { method: 'POST', body: { number: f.number, label: f.label, sort_order: Number(f.sort_order || 0) } });
      setMsg({ ok: true, text: 'Number added.' });
      draft.clear();
      form.reset();
      onChange();
    } catch (err) {
      setMsg({ ok: false, text: fail(err, 'Could not save.') });
    } finally {
      setAdding(false);
    }
  }
  async function patch(s: AdminHeroStat, body: Partial<AdminHeroStat>) {
    try { await api(`/content/hero/stats/${s.id}`, { method: 'PATCH', body }); onChange(); }
    catch (e) { toast(fail(e, 'Could not change it. Please try again.'), 'error'); }
  }
  async function remove(s: AdminHeroStat) {
    if (!confirm(`Delete "${s.number} ${s.label}"?`)) return;
    try { await api(`/content/hero/stats/${s.id}`, { method: 'DELETE' }); onChange(); }
    catch (e) { toast(fail(e, 'Could not delete it. Please try again.'), 'error'); }
  }

  return (
    <section className="space-y-3">
      <div>
        <h2 className="font-semibold">Numbers next to the banner</h2>
        <p className="text-xs text-slate-500">
          {active === 0 ? 'None switched on: the home page shows the live counts from the catalogue.' : `${active} of at most ${hero.max_stats} switched on.`}
          {' '}Whole numbers count up on the page; text like “0.9–3 g” shows as written.
        </p>
      </div>
      <form ref={formEl} method="post" onSubmit={add} className="card grid gap-3 p-4 md:grid-cols-6">
        <DraftNote draft={draft} className="md:col-span-6" />
        <div><label className="label" htmlFor="s-number">Number</label><input id="s-number" name="number" required maxLength={12} className="input" placeholder="24" /></div>
        <div className="md:col-span-3"><label className="label" htmlFor="s-label">Label</label><input id="s-label" name="label" required minLength={2} maxLength={60} className="input" placeholder="items and pack sizes to choose from" /></div>
        <div><label className="label" htmlFor="s-order">Order</label><input id="s-order" type="number" name="sort_order" defaultValue={hero.stats.length} className="input" /></div>
        <div className="flex items-end"><button disabled={adding} className="btn-dark w-full">Add</button></div>
        <div className="md:col-span-6"><Msg msg={msg} /></div>
      </form>
      <div className="card divide-y">
        {hero.stats.length === 0 && <p className="p-4 text-sm text-slate-500">No numbers yet.</p>}
        {hero.stats.map((s) => (
          <div key={s.id} className="flex flex-wrap items-center gap-2 p-3 text-sm">
            <span className="min-w-12 font-bold tabular-nums">{s.number}</span>
            <span className="flex-1">{s.label}</span>
            <span className="text-xs text-slate-500">order {s.sort_order}</span>
            <Pill value={s.is_active ? 'ok' : 'off'} label={s.is_active ? 'on' : 'off'} />
            <span className="flex gap-3 text-xs">
              <button onClick={() => patch(s, { is_active: !s.is_active })} className="underline">{s.is_active ? 'Switch off' : 'Switch on'}</button>
              <button onClick={() => remove(s)} className="text-red-700 underline">Delete</button>
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}
