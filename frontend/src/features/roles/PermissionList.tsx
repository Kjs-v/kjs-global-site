'use client';
// The permissions as 8 areas that open one at a time; a closed area says what is on. Used wherever one person's
// permissions are ticked (a person's page, approving a sign-up). It only shows and reports ticks: the page that uses
// it keeps them, so opening or closing an area never changes or loses one.
import { useId, useState } from 'react';
import { Icon } from '@/shared/ui/icons';
import { permissionAreas, type PermissionRow } from './roles';

export type Tick = { on: boolean; locked: boolean; note?: string };

export default function PermissionList<P extends PermissionRow>({ perms, tick, onToggle, busy = false }: {
  perms: P[]; tick: (p: P) => Tick; onToggle: (key: string) => void; busy?: boolean;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const id = useId();
  return (
    <div className="space-y-2">
      {permissionAreas(perms).map(({ area, rows }, i) => {
        const shown = open === area;
        const on = rows.filter((p) => tick(p).on);
        return (
          <div key={area} className={`overflow-hidden rounded-xl border bg-white ${shown ? 'border-blue-600' : 'border-slate-200'}`}>
            <button type="button" aria-expanded={shown} aria-controls={`${id}-${i}`} onClick={() => setOpen(shown ? null : area)}
              className={`flex min-h-[52px] w-full items-center gap-3 px-4 py-2.5 text-left focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-blue-600 ${shown ? 'bg-blue-50' : 'hover:bg-slate-50'}`}>
              <span className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-3">
                <span className={`block text-[15px] font-bold sm:w-48 sm:shrink-0 ${shown ? 'text-blue-700' : 'text-slate-900'}`}>{area}</span>
                <span className="block min-w-0 text-sm text-slate-500">{on.map((p) => p.name).join(', ') || 'No access'}</span>
              </span>
              <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${on.length ? 'bg-blue-100 text-blue-700' : 'bg-slate-100 text-slate-500'}`}>{on.length} of {rows.length}</span>
              <Icon name="chevron" className={`h-4 w-4 shrink-0 text-slate-500 transition-transform motion-reduce:transition-none ${shown ? 'rotate-180' : ''}`} />
            </button>
            <div id={`${id}-${i}`} hidden={!shown} className="border-t border-slate-200 p-4">
              <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
                {rows.map((p) => {
                  const t = tick(p);
                  return (
                    <label key={p.key} className="flex items-start gap-2.5 text-sm">
                      <input type="checkbox" checked={t.on} disabled={t.locked || busy} onChange={() => onToggle(p.key)} className="mt-0.5 h-4 w-4 shrink-0" />
                      <span className="min-w-0">
                        <span className="text-slate-900">{p.name}</span>
                        {t.note && <span className="text-xs text-slate-500"> ({t.note})</span>}
                        {p.detail && <span className="block text-[13px] leading-snug text-slate-500">{p.detail}</span>}
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
