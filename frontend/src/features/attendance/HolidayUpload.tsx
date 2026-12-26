'use client';
// Holidays page: a whole list from an Excel / CSV file. Step 1 reads and checks every row (nothing saved),
// step 2 adds the good rows together, all or none.
import { useRef, useState } from 'react';
import { api, upload } from '@/shared/lib/api';
import { errorText } from '@/shared/ui/LoadError';
import Spinner from '@/shared/ui/Spinner';
import { useToast } from '@/shared/ui/Toast';
import { Button, Chip, Msg, fmtDay } from '@/shared/ui/ui';
import { goodRows, holidays, rowStatus, sampleHref, yearsOf, type HolidayRow } from './holiday-file';

export default function HolidayUpload({ year, onAdded }: { year: number; onAdded: (years: number[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState('');
  const [rows, setRows] = useState<HolidayRow[] | null>(null);
  const [busy, setBusy] = useState<'' | 'reading' | 'saving'>('');
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const toast = useToast();

  async function read(e: React.ChangeEvent<HTMLInputElement>) {
    const picked = e.target.files?.[0];
    if (!picked) return;
    setBusy('reading');
    setMsg(null);
    setRows(null);
    try {
      const form = new FormData();
      form.set('file', picked);
      setRows(await upload<HolidayRow[]>('/admin/holidays/import/preview', form));
      setFile(picked.name);
    } catch (x) {
      setMsg({ ok: false, text: errorText(x, 'Could not read the file.') });
    } finally {
      setBusy('');
      if (input.current) input.current.value = ''; // the same file, corrected, can be chosen again
    }
  }

  const good = goodRows(rows ?? []);
  const past = good.filter((r) => r.past).length;

  async function save() {
    setBusy('saving');
    setMsg(null);
    try {
      const body = { holidays: good.map(({ day, name }) => ({ day, name })) };
      const r = await api<{ added: number; skipped: number }>('/admin/holidays/import', { method: 'POST', body });
      const years = yearsOf(good.map((g) => g.day)); // named, as the list below shows one year only
      toast(`Added ${holidays(r.added)} (${years.join(', ')})${r.skipped ? `, ${r.skipped} already there` : ''}`);
      setRows(null);
      onAdded(years);
    } catch (x) {
      setMsg({ ok: false, text: errorText(x, 'Could not save. Nothing was added.') });
    } finally {
      setBusy('');
    }
  }

  return (
    <section className="card space-y-3 p-4" aria-label="Add holidays from a file">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold text-portal-ink">Add many from a file</h2>
          <p className="text-sm text-portal-muted">
            Excel (.xlsx) or CSV with two columns: Date (day first, like 26/01/{year}) and Name.{' '}
            <a href={sampleHref(year)} download="holidays-sample.csv" className="text-portal-gold-text underline">Download sample</a>
          </p>
        </div>
        <Button disabled={!!busy} onClick={() => input.current?.click()}>
          {busy === 'reading' && <Spinner />}{busy === 'reading' ? 'Reading…' : rows ? 'Choose another file' : 'Upload file'}
        </Button>
        <input ref={input} type="file" accept=".xlsx,.csv" className="hidden" aria-label="Holiday file" onChange={read} />
      </div>
      <Msg msg={msg} keep />
      {rows && (
        <>
          <p className="text-sm text-portal-text" role="status">
            <b>{file}</b>: {good.length} ready, {rows.length - good.length} skipped. Check the dates before adding.
          </p>
          <ul className="max-h-[28rem] divide-y overflow-auto rounded-lg border">
            {rows.map((r, i) => {
              const s = rowStatus(r);
              return (
                <li key={i} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
                  <span className="min-w-0 break-words">
                    <span className="font-semibold text-portal-ink">{r.name || '(no name)'}</span>{' '}
                    <span className="text-portal-muted">· {r.day ? fmtDay(r.day, true) : r.text || '(no date)'}</span>
                  </span>
                  <Chip tone={s.tone}>{s.text}</Chip>
                </li>
              );
            })}
          </ul>
          {past > 0 && (
            <p className="text-sm font-semibold text-amber-800">
              {holidays(past)} in the past: attendance and leave already counted for {past === 1 ? 'that day' : 'those days'} can change.
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" disabled={!good.length || !!busy} onClick={save}>
              {busy === 'saving' && <Spinner />}{busy === 'saving' ? 'Adding…' : `Add ${holidays(good.length)}`}
            </Button>
            <Button disabled={!!busy} onClick={() => { setRows(null); setMsg(null); }}>Cancel</Button>
          </div>
        </>
      )}
    </section>
  );
}
