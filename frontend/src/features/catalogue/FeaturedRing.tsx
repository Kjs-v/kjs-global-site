'use client';
// The products page's featured ring (featured_ring), as in the catalogue design (7 Dec 2026): up to 8 product cards
// turning slowly on a 3D ring, with ← Pause →. It shows the best sellers (Admin > Products "Best seller"), or every
// product when none is marked. With more than one category, a "Show category" menu picks the cards.
// One full turn takes `seconds` (site_ui.ini featured_ring_seconds). It pauses with the Pause button, while the mouse
// is over it, while a keyboard user is on its controls, and while it is off screen. Visitors who ask for less motion
// get it paused at first (Play still starts it). The server writes the first places (cardPlace), so the cards
// never sit in a pile before scripts run.
import Image from 'next/image';
import Link from 'next/link';
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { Product } from './api';
import { cardPlace, imageOf, isUploaded } from './catalogue';

const MAX_CARDS = 8;

export default function FeaturedRing({ products, seconds, title = 'Our products' }: { products: Product[]; seconds: number; title?: string }) {
  const id = useId();
  // The categories among these products, in the order they first come (the menu shows only with two or more)
  const cats = useMemo(() => {
    const seen = new Map<string, string>();
    for (const p of products) if (p.category_slug && !seen.has(p.category_slug)) seen.set(p.category_slug, p.category_name || p.category_slug);
    return [...seen];
  }, [products]);
  const [cat, setCat] = useState('');
  const shown = useMemo(() => (cat ? products.filter((p) => p.category_slug === cat) : products).slice(0, MAX_CARDS), [products, cat]);
  const n = shown.length;
  const [playing, setPlaying] = useState(true);
  const section = useRef<HTMLElement>(null); // hover and keyboard focus count anywhere in it (also on ← Pause →)
  const stage = useRef<HTMLDivElement>(null);
  const cards = useRef<(HTMLLIElement | null)[]>([]);
  const angle = useRef(0);
  const target = useRef<number | null>(null); // where ← → is heading; null = turning on its own
  const kick = useRef<() => void>(() => {});
  const stepRef = useRef<(by: number) => void>(() => {});
  const playingRef = useRef(playing);
  playingRef.current = playing;

  // Less motion asked: start paused (the Play button still turns it)
  useEffect(() => {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) setPlaying(false);
  }, []);

  useEffect(() => {
    const box = section.current, ring = stage.current;
    if (!box || !ring || n === 0) return;
    angle.current = 0;
    target.current = null;
    const gap = (Math.PI * 2) / n;
    const fullTurnMs = Math.max(1, seconds) * 1000;
    let hovered = false, keyed = false, visible = true, frame = 0, last = 0;
    const draw = () => cards.current.forEach((el, i) => { if (el) Object.assign(el.style, cardPlace(i, angle.current, n)); });
    const moving = () => target.current !== null || (playingRef.current && !hovered && !keyed);
    const tick = (now: number) => {
      frame = 0;
      const dt = last ? Math.min(now - last, 40) : 0;
      last = now;
      if (target.current !== null) {
        angle.current += (target.current - angle.current) * Math.min(1, dt / 165);
        if (Math.abs(target.current - angle.current) < 0.004) { angle.current = target.current; target.current = null; }
      } else if (playingRef.current && !hovered && !keyed) {
        angle.current -= (dt * Math.PI * 2) / fullTurnMs;
      }
      draw();
      if (visible && moving()) frame = requestAnimationFrame(tick); else last = 0;
    };
    const go = () => { if (!frame && visible && moving()) frame = requestAnimationFrame(tick); };
    kick.current = go;
    const step = (by: number) => { target.current = Math.round((target.current ?? angle.current) / gap) * gap + gap * by; go(); };
    stepRef.current = step;
    const on: [string, (e: Event) => void][] = [
      ['pointerenter', (e) => { if ((e as PointerEvent).pointerType === 'mouse') hovered = true; }],
      ['pointerleave', () => { hovered = false; go(); }],
      ['focusin', (e) => {
        const el = e.target as Element;
        keyed = el.matches?.(':focus-visible') ?? false;
        // A keyboard user on a card: the ring turns that card to the front (else it may sit hidden at the back)
        const i = keyed ? cards.current.findIndex((c) => c?.contains(el)) : -1;
        if (i >= 0) {
          const want = -i * gap; // the angle that puts card i in front
          const off = ((((want - angle.current) % (Math.PI * 2)) + Math.PI * 3) % (Math.PI * 2)) - Math.PI; // shortest way round
          target.current = angle.current + off;
          if (!frame && visible) frame = requestAnimationFrame(tick);
        }
      }],
      ['focusout', () => { keyed = false; go(); }],
    ];
    on.forEach(([k, f]) => box.addEventListener(k, f));
    const seen = new IntersectionObserver(([e]) => { visible = e.isIntersecting; go(); });
    seen.observe(ring);
    draw();
    go();
    return () => {
      cancelAnimationFrame(frame);
      seen.disconnect();
      on.forEach(([k, f]) => box.removeEventListener(k, f));
    };
  }, [n, seconds, cat]);
  useEffect(() => { kick.current(); }, [playing]);

  if (products.length === 0) return null;
  const ctl = 'grid min-h-11 min-w-11 place-items-center rounded-full border border-site-line bg-site-card px-3 text-sm font-bold text-site-navy hover:border-site-gold';
  return (
    <section ref={section} aria-labelledby={`${id}-t`} className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id={`${id}-t`} className="text-[clamp(28px,3.3vw,46px)] font-extrabold leading-tight text-site-navy">{title}</h2>
        <div className="flex gap-1.5">
          <button type="button" onClick={() => stepRef.current(1)} aria-label="Previous product" className={ctl}>←</button>
          <button type="button" onClick={() => setPlaying((v) => !v)} aria-pressed={!playing} className={ctl}>{playing ? 'Pause' : 'Play'}</button>
          <button type="button" onClick={() => stepRef.current(-1)} aria-label="Next product" className={ctl}>→</button>
        </div>
      </div>
      {cats.length > 1 && (
        <label className="block text-[15px] text-site-muted">
          Show category
          <select value={cat} onChange={(e) => setCat(e.target.value)} className="ml-2 min-h-10 rounded-lg border border-site-line bg-site-card px-2.5 text-site-navy">
            <option value="">All categories</option>
            {cats.map(([slug, name]) => <option key={slug} value={slug}>{name}</option>)}
          </select>
        </label>
      )}
      {/* The stage: container-type for the cards' places (cqw), perspective for the 3D turn */}
      <div
        ref={stage}
        className="relative h-[clamp(330px,38vw,450px)] overflow-hidden rounded-3xl border border-[#9cb1c8] bg-[radial-gradient(ellipse_at_50%_42%,#f4f8fc_4%,#e1ebf5_55%,#b9cde1_100%)] shadow-[0_16px_36px_#0f172a23] [container-type:size] [perspective-origin:center_49%] [perspective:850px] dark:border-site-line dark:bg-[radial-gradient(ellipse_at_50%_42%,#24334f_4%,#18243b_55%,#0e1727_100%)] dark:shadow-none"
      >
        <ul className="absolute inset-0 m-0 list-none p-0 [transform-style:preserve-3d]" aria-label={title}>
          {shown.map((p, i) => {
            const img = imageOf(p);
            return (
              <li
                key={p.slug}
                ref={(el) => { cards.current[i] = el; }}
                style={cardPlace(i, 0, n)}
                className="absolute left-1/2 top-1/2 w-[clamp(140px,20vw,240px)] overflow-hidden rounded-2xl border border-[#a7b8cb] bg-site-card shadow-[0_16px_24px_#0f172a32] will-change-transform dark:border-[#3a4a66]"
              >
                <Link href={`/products/${p.slug}`} className="block no-underline">
                  {/* a plain block of fixed height: inside a grid, the photo's h-full would not follow it (the photo spilled over) */}
                  <span className="flex h-[clamp(96px,11vw,150px)] items-center justify-center bg-[#fff]">
                    {img
                      ? <Image src={img} unoptimized={isUploaded(img)} alt="" width={240} height={150} className="h-full w-full object-contain" />
                      : <span className="px-3 text-center text-sm font-semibold text-[#475569]">{p.name}</span>}
                  </span>
                  <span className="block px-3 pt-2.5 text-xs font-extrabold uppercase tracking-[0.09em] text-site-rust">{p.category_name}</span>
                  <span className="block px-3 pb-3.5 pt-0.5 font-bold leading-snug tracking-tight text-site-navy">{p.name}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
