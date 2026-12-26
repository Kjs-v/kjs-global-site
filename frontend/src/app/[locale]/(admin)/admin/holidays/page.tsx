'use client';
// Holiday calendar: used by attendance, order-board deadlines and auto-assign.
import { useEffect, useRef, useState } from 'react';
import { useFormDraft } from '@/shared/lib/useFormDraft';
import DraftNote from '@/shared/ui/DraftNote';
import { useToast } from '@/shared/ui/Toast';
import { Button, Msg, PageTitle, fmtDay } from '@/shared/ui/ui';
import { api } from '@/shared/lib/api';
import { type Holiday } from '@/features/attendance/api';
import HolidayUpload from '@/features/attendance/HolidayUpload';
import LoadError, { errorText } from '@/shared/ui/LoadError';

export default function HolidaysPage() {
  const [year, setYear] = useState(new Date().getFullYear());
  const [rows, setRows] = useState<Holiday[]>([]);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [loadErr, setLoadErr] = useState<unknown>(null);
  const toast = useToast();

  const [asked, setAsked] = useState(0); // + 1 = ask again, always for the year on screen now
  const load = () => setAsked((n) => n + 1);
  useEffect(() => {
    let current = true; // the year changed since: a late answer for the old year is dropped
    setLoadErr(null);
    api<Holiday[]>(`/admin/holidays?year=${year}`)
      .then((r) => { if (current) setRows(r); })
      .catch((e) => { if (current) { setRows([]); setLoadErr(e); } });
    return () => { current = false; };
  }, [year, asked]);

  const formEl = useRef<HTMLFormElement>(null);
  const draft = useFormDraft('new-holiday', formEl); // a holiday typed and left: kept for draft_hours

  async function add(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = Object.fromEntries(new FormData(form));
    try {
      await api('/admin/holidays', { method: 'POST', body: f });
      setMsg(null);
      toast(`Added ${f.name} to the holidays`);
      draft.clear();
      form.reset();
      load();
    } catch (err) {
      setMsg({ ok: false, text: errorText(err, 'Could not save.') });
    }
  }

  async function remove(h: Holiday) {
    if (!confirm(`Remove ${h.name} (${fmtDay(h.day, true)})?`)) return;
    await api(`/admin/holidays/${h.id}`, { method: 'DELETE' });
    load();
  }

  return (
    <div className="space-y-6">
      <PageTitle title="Holidays" sub="Working days are Monday to Saturday minus these dates.">
        <div className="flex items-center gap-2">
          <Button size="sm" aria-label="Previous year" onClick={() => setYear(year - 1)}><span aria-hidden>←</span></Button>
          <span className="min-w-[3.5rem] text-center font-display text-lg font-bold text-portal-ink" aria-live="polite">{year}</span>
          <Button size="sm" aria-label="Next year" onClick={() => setYear(year + 1)}><span aria-hidden>→</span></Button>
        </div>
      </PageTitle>
      <form ref={formEl} method="post" onSubmit={add} className="card flex flex-wrap items-end gap-3 p-4">
        <DraftNote draft={draft} className="w-full" />
        <div><label className="label">Date</label><input type="date" name="day" required className="input" /></div>
        <div className="min-w-[14rem] flex-1"><label className="label">Name</label><input name="name" required minLength={2} maxLength={100} className="input" placeholder="Diwali" /></div>
        <Button type="submit" variant="primary">Add holiday</Button>
        <div className="w-full"><Msg msg={msg} /></div>
      </form>
      {/* A file for another year only: go to that year, so the new holidays are on screen */}
      <HolidayUpload year={year} onAdded={(years) => { setYear((y) => (years.includes(y) ? y : years[0])); load(); }} />
      <div className="card divide-y">
        {loadErr ? <LoadError error={loadErr} onRetry={load} className="m-3" />
          : rows.length === 0 && <p className="p-4 text-sm text-portal-muted">No holidays for {year} yet.</p>}
        {rows.map((h) => (
          <div key={h.id} className="flex items-center justify-between p-3 text-sm">
            <span><span className="font-semibold text-portal-ink">{h.name}</span> <span className="text-portal-muted">· {fmtDay(h.day, true)}</span></span>
            <Button size="sm" variant="danger" onClick={() => remove(h)}>Remove<span className="sr-only"> {h.name}</span></Button>
          </div>
        ))}
      </div>
    </div>
  );
}
