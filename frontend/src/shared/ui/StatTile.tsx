'use client';
// Number tiles for the admin overview (UI updates part 2, step 2): a coloured icon circle, a number that
// counts up when the page opens, and an optional trend line ("▲ 3 vs last week") and sparkline.
// newlook: classes = the new portal look only (config/portal.ini new_look, shared/ui/tokens.css).
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Icon, type IconName } from './icons';

/** Counts from 0 up to `target` in about `ms` (eases out, so it slows down at the end). Shows the final
 * number at once for people who ask their system for less motion. */
export function useCountUp(target: number, ms = 800) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || target === 0) {
      setN(target);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const step = (t: number) => {
      const p = Math.min(1, (t - start) / ms);
      setN(Math.round(target * (1 - (1 - p) ** 3)));
      if (p < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target, ms]);
  return n;
}

// Each colour: the icon circle, plus the number colour when the tile needs attention
const TONES = {
  blue: 'bg-sky-100 text-sky-700',
  green: 'bg-emerald-100 text-emerald-700',
  gold: 'bg-gold/20 text-gold-dark',
  violet: 'bg-violet-100 text-violet-700',
  slate: 'bg-slate-100 text-slate-600',
  red: 'bg-red-100 text-red-700', // overdue: needs action now
} as const;

export type Tone = keyof typeof TONES;

/** "▲ 3 vs last week" (green), "▼ 2 vs last week" (red) or "Same as last week" (grey). */
function Trend({ now, before }: { now: number; before: number }) {
  const diff = now - before;
  if (diff === 0) return <p className="mt-1 text-xs text-slate-400 newlook:mt-2">Same as last week</p>;
  const up = diff > 0;
  // New look: a small coloured pill ("▲ 3 more than last week")
  return (
    <p className={`mt-1 text-xs font-semibold newlook:mt-2 newlook:inline-flex newlook:items-center newlook:gap-1 newlook:rounded-md newlook:px-1.5 newlook:py-0.5 ${up ? 'text-emerald-600 newlook:bg-[#ecfdf3] newlook:text-[#067647]' : 'text-red-600 newlook:bg-[#fef3f2] newlook:text-[#b42318]'}`}>
      <span aria-hidden>{up ? '▲' : '▼'}</span> {Math.abs(diff)} {up ? 'more' : 'fewer'} than last week
    </p>
  );
}

/** A small line of the last few values. Read out as words ("Last 7 days: 3, 5, 4…"): it is not decoration. */
export function Sparkline({ values, label, className = '' }: { values: number[]; label: string; className?: string }) {
  if (values.length < 2) return null;
  const w = 96, h = 36, top = Math.max(...values), low = Math.min(...values);
  const span = top - low || 1;
  const pts = values.map((v, i) => `${((i / (values.length - 1)) * w).toFixed(1)},${(h - 3 - ((v - low) / span) * (h - 6)).toFixed(1)}`);
  return (
    <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`${label}: ${values.join(', ')}`} className={`h-9 w-24 shrink-0 overflow-visible ${className}`}>
      <polyline points={pts.join(' ')} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export default function StatTile({ label, value, icon, tone, href, alert, hint, trend, spark }: {
  label: string; value: number; icon: IconName; tone: Tone; href?: string;
  alert?: boolean; // the number needs action (e.g. people waiting): shown in the tile's colour, with a dot
  hint?: string; // small grey line under the number
  trend?: { now: number; before: number };
  spark?: { values: number[]; label: string }; // e.g. the last 7 days, oldest first; label: "Last 7 days"
}) {
  const shown = useCountUp(value);
  const body = (
    <div className={`card relative h-full p-4 transition duration-200 motion-reduce:transition-none newlook:rounded-2xl newlook:border-portal-line newlook:p-[18px] newlook:shadow-portal ${href ? 'hover:-translate-y-0.5 hover:shadow-md' : ''}`}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 newlook:text-sm newlook:normal-case newlook:tracking-normal newlook:text-portal-text">{label}</p>
        <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full newlook:rounded-[10px] ${TONES[tone]}`}>
          <Icon name={icon} />
        </span>
      </div>
      {/* The real number for screen readers; the counting one is only for the eye */}
      <div className="flex items-end justify-between gap-2">
        <div className="min-w-0">
          <p className={`mt-1 text-3xl font-bold tabular-nums newlook:mt-3 newlook:font-display newlook:text-[30px] newlook:font-extrabold newlook:leading-none newlook:tracking-tight ${alert ? TONES[tone].split(' ')[1] : 'newlook:text-portal-ink'}`}>
            <span aria-hidden>{shown}</span>
            <span className="sr-only">{value}</span>
          </p>
          {trend ? <Trend {...trend} /> : hint && <p className="mt-1 text-xs text-slate-400 newlook:mt-2 newlook:text-portal-muted">{hint}</p>}
        </div>
        {spark && <Sparkline {...spark} className={TONES[tone].split(' ')[1]} />}
      </div>
      {alert && <span aria-hidden className="absolute left-2 top-2 h-2 w-2 animate-pulse rounded-full motion-reduce:animate-none ${tone === 'red' ? 'bg-red-600' : 'bg-gold'}" />}
    </div>
  );
  return href ? <Link href={href} className="block rounded-xl newlook:rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-gold">{body}</Link> : body;
}
