// A policy as a picture: the 12 months of the leave year with the days that come, and what is left at its end.
import { monthName, nDays, yearEnd, yearOf, type Rule } from './policy';

/** The 12 months. `small`: on a type's card, no numbers. */
export function MonthStrip({ rule, small = false }: { rule: Rule; small?: boolean }) {
  const year = yearOf(rule);
  const name = (i: number) => monthName(rule.cycle_start_month, i);
  const said = year.map((n, i) => (n ? `${name(i)} ${n}` : '')).filter(Boolean).join(', ');
  if (small) {
    return (
      <div role="img" aria-label={`Days come in: ${said || 'no month'}`} className="flex gap-1">
        {year.map((n, i) => <span key={i} title={`${name(i)}: ${nDays(n)}`} className={`h-2 flex-1 rounded-full ${n ? 'bg-portal-gold' : 'bg-portal-line'}`} />)}
      </div>
    );
  }
  return (
    <ol aria-label="Days that come in each month" className="grid grid-cols-6 gap-1.5 sm:grid-cols-12">
      {year.map((n, i) => (
        <li key={i} className={`rounded-lg border px-1 py-2 text-center ${n ? 'border-portal-gold bg-portal-gold/15' : 'border-portal-line'}`}>
          <span className="block text-[11px] font-medium text-portal-muted">{name(i).slice(0, 3)}</span>
          <span className={`block text-sm font-bold tabular-nums ${n ? 'text-portal-ink' : 'text-portal-muted'}`}>{n ? `+${n}` : '–'}</span>
        </li>
      ))}
    </ol>
  );
}

const END = [
  { key: 'carried', label: 'carry on', tone: 'bg-portal-gold' },
  { key: 'encashed', label: 'are encashed', tone: 'bg-emerald-600' },
  { key: 'ended', label: 'end', tone: 'bg-slate-400' },
] as const;

/** "Someone who used none of the 18 days": a bar cut into what carries on, is encashed and ends. */
export function YearEnd({ rule }: { rule: Rule }) {
  const end = yearEnd(rule);
  const parts = END.filter((x) => end[x.key] > 0);
  if (!parts.length) return null;
  return (
    <div>
      <p className="mb-2 text-[13px] text-portal-text">If someone used none of the {nDays(rule.entitlement)}, on 1 {monthName(rule.cycle_start_month, 0)}:</p>
      <div aria-hidden className="flex h-2.5 gap-0.5 overflow-hidden rounded-full">
        {parts.map((x) => <span key={x.key} className={x.tone} style={{ flexGrow: end[x.key] }} />)}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-portal-text">
        {parts.map((x) => (
          <li key={x.key} className="flex items-center gap-1.5">
            <span aria-hidden className={`h-2.5 w-2.5 rounded-full ${x.tone}`} /><b className="text-portal-ink">{end[x.key]}</b> {x.label}
          </li>
        ))}
      </ul>
    </div>
  );
}
