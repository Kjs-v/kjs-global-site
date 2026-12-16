'use client';
// The TV's building blocks: cards, numbers that count up, rings, bars. Sizes are for the 1920 x 1080 canvas.
import { createContext, useContext, useEffect, useState, type CSSProperties, type ReactNode } from 'react';
import s from './screen.module.css';

export const ACCENT = '#60A5FA';
export const AMBER = '#FDBA74';
export const GREEN = '#6EE7B7';
export const MUTED = '#9FB0C8';
export const TRACK = '#1C2741';

/** How long numbers count up, and a key that changes each time a page shows (so they count again). */
export const CountUp = createContext<{ ms: number; run: number }>({ ms: 0, run: 0 });

/** A number that counts up from 0 when its page shows (easing out); null shows a dash. */
export function Num({ value, size, color, suffix = '' }: { value: number | null | undefined; size: number; color?: string; suffix?: string }) {
  const { ms, run } = useContext(CountUp);
  const [shown, setShown] = useState(ms ? 0 : (value ?? 0)); // counting up: start from 0, never flash the end
  useEffect(() => {
    if (value == null) return;
    const reduced = typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!ms || reduced) {
      setShown(value);
      return;
    }
    const start = performance.now();
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      setShown(Math.round(value * (1 - (1 - t) * (1 - t))));
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, ms, run]);
  return (
    <span className={s.num} style={{ fontSize: size, color }}>
      {value == null ? '–' : `${shown.toLocaleString('en-IN')}${suffix}`}
    </span>
  );
}

export function Card({ children, warn, style, label }: { children: ReactNode; warn?: boolean; style?: CSSProperties; label?: string }) {
  return (
    <section aria-label={label} className={`${s.card} ${warn ? s.warn : ''}`} style={style}>
      {children}
    </section>
  );
}

export function Label({ children, color }: { children: ReactNode; color?: string }) {
  return (
    <div className={s.lbl} style={color ? { color } : undefined}>
      {children}
    </div>
  );
}

export function Muted({ children, color, size }: { children: ReactNode; color?: string; size?: number }) {
  return (
    <div className={s.muted} style={{ color, fontSize: size }}>
      {children}
    </div>
  );
}

/** A thin bar filled to `part` of `whole` (0 of 0: empty). */
export function Meter({ part, whole, color = ACCENT, height = 10 }: { part: number; whole: number | null; color?: string; height?: number }) {
  const pct = whole ? Math.min(100, Math.round((100 * part) / whole)) : 0;
  return (
    <div style={{ height, borderRadius: height / 2, background: TRACK, overflow: 'hidden' }}>
      <div className={s.growX} style={{ width: `${pct}%`, height: '100%', background: color, borderRadius: height / 2 }} />
    </div>
  );
}

/** A ring showing a percent (null: an empty ring and a dash). */
export function Ring({ percent, size, color = ACCENT, label }: { percent: number | null; size: number; color?: string; label: string }) {
  const full = 2 * Math.PI * 56;
  const len = percent == null ? 0 : (full * Math.max(0, Math.min(100, percent))) / 100;
  return (
    <svg width={size} height={size} viewBox="0 0 140 140" role="img" aria-label={label}>
      <circle cx="70" cy="70" r="56" fill="none" stroke={TRACK} strokeWidth="14" />
      {percent != null && (
        <circle
          cx="70" cy="70" r="56" fill="none" stroke={color} strokeWidth="14" strokeLinecap="round"
          className={s.ring} style={{ ['--len' as string]: len } as CSSProperties}
          strokeDasharray={`${len} ${full}`} transform="rotate(-90 70 70)"
        />
      )}
      <text x="70" y="78" textAnchor="middle" fill="#E8EEF8" fontSize="30" fontWeight="600" className={s.num}>
        {percent == null ? '–' : `${percent}%`}
      </text>
    </svg>
  );
}

/** Day bars (oldest first, today last); today's bar in the accent colour. */
export function DayBars({ values, label }: { values: number[]; label: string }) {
  const top = Math.max(1, ...values);
  return (
    <div role="img" aria-label={label} style={{ flex: 1, minHeight: 0, display: 'flex', alignItems: 'flex-end', gap: 14, paddingTop: 8, borderBottom: `2px solid ${TRACK}` }}>
      {values.map((v, i) => (
        <div key={i} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'flex-end', gap: 8, height: '100%' }}>
          <span style={{ fontSize: 18, color: MUTED }}>{v}</span>
          <div
            className={s.grow}
            style={{
              animationDelay: `${i * 0.04}s`, width: '100%', height: `${Math.max(2, (78 * v) / top)}%`,
              borderRadius: '8px 8px 2px 2px', background: i === values.length - 1 ? ACCENT : '#2A3B5E',
            }}
          />
        </div>
      ))}
    </div>
  );
}

/** Names with a count and a bar each (sources, countries). */
export function BarList({ rows, empty }: { rows: { name: string; count: number }[]; empty: string }) {
  const top = Math.max(1, ...rows.map((r) => r.count));
  if (!rows.length) return <Muted>{empty}</Muted>;
  return (
    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'space-around' }}>
      {rows.map((r) => (
        <div key={r.name} style={{ display: 'grid', gridTemplateColumns: '170px minmax(0,1fr) 50px', gap: 12, alignItems: 'center' }}>
          <span style={{ fontSize: 19, color: '#C9D3E3', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{r.name}</span>
          <div style={{ height: 10, borderRadius: 5, background: TRACK }}>
            <div className={s.growX} style={{ width: `${(100 * r.count) / top}%`, height: '100%', borderRadius: 5, background: ACCENT }} />
          </div>
          <span className={s.num} style={{ fontSize: 22, textAlign: 'right' }}>{r.count}</span>
        </div>
      ))}
    </div>
  );
}

export { change, minutes } from './clock';

export const cardBox: CSSProperties = { padding: '26px 30px', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' };
export const blinkClass = s.blink;
export const pulseClass = s.pulse;
export const pingClass = s.ping;
export const lineClass = s.line;
export const popClass = s.pop;
export const shrinkClass = s.shrink;
export const styles = s;
