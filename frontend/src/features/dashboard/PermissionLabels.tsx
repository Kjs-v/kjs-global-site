'use client';
// One person's permissions in the staff table: a small label per area ("Leads 1/4"); a click opens what is inside.
// Only shows: changing them is on the person's Edit page. The table keeps which one is open (one at a time).
import { useId } from 'react';
import type { HeldArea } from '@/features/roles/roles';

export default function PermissionLabels({ areas, open, onToggle }: {
  areas: HeldArea[]; open: string | null; onToggle: (area: string) => void;
}) {
  const id = useId();
  const shown = areas.find((a) => a.area === open);
  if (!areas.length) return <>No access</>;
  return (
    <div>
      <div className="flex flex-wrap gap-1.5">
        {areas.map(({ area, on, rows }) => (
          <button key={area} type="button" aria-expanded={area === open} aria-controls={area === open ? id : undefined} onClick={() => onToggle(area)}
            className={`inline-flex min-h-[32px] items-center gap-1.5 whitespace-nowrap rounded-[7px] border px-2.5 py-1 text-xs font-semibold text-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-blue-600 ${area === open ? 'border-blue-600 bg-blue-50' : 'border-slate-200 bg-slate-100 hover:border-slate-300'}`}>
            {area} <span className="font-normal text-slate-600">{on}/{rows.length}</span>
          </button>
        ))}
      </div>
      {shown && (
        <ul id={id} aria-label={shown.area} className="mt-2.5 grid gap-x-4 gap-y-2 rounded-[10px] border border-portal-line bg-slate-50 px-3.5 py-3 text-[13px] sm:grid-cols-2">
          {shown.rows.map((p) => (
            <li key={p.key} className={`flex gap-2 ${p.has ? 'text-portal-ink' : 'text-portal-muted'}`}>
              <span aria-hidden className={`font-bold ${p.has ? 'text-emerald-700' : 'text-red-700'}`}>{p.has ? '✓' : '✗'}</span>
              <span>{p.name}{!p.has && ' (no access)'}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
