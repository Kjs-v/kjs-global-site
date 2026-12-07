'use client';
// The new home page: the packs we make for clients (Admin > Website builder > Client packs) on a turning ring, as in
// the catalogue design (7 Dec 2026). The front pack is big and in front; the others get smaller and fainter towards
// the back. The ring has RING_SLOTS places however many packs there are, and a pack passes the front every
// `seconds` / RING_SLOTS (site_ui.ini pack_carousel_seconds). ‹ › turn it by one pack.
// The server already writes every pack's place (ringStyle, in container units), so the page arrives spread out,
// also before or without scripts; the browser then moves them with the same values.
// It pauses while the mouse is over it, while a finger is held on it (phones have no hover), while a keyboard user is
// on its buttons, while it is off screen, and always for visitors who ask for less motion (the buttons still turn it).
import { useEffect, useRef } from 'react';
import type { PublicPack } from '@/features/website-builder';
import { loopSeconds, repeatToFill, ringPlace, ringStyle, RING_SLOTS } from './showcase';

// Fewer packs than this are repeated (in whole rounds), so the ring always looks full
const MIN_ON_RING = RING_SLOTS;
// Fixed dark shadows: the theme's navy turns near-white in dark mode, which made white glows there
const SHADOW = 'rgb(15 23 42 / 0.22)';

export default function PackCarousel({ packs, seconds }: { packs: PublicPack[]; seconds: number }) {
  const stage = useRef<HTMLDivElement>(null);
  const items = useRef<(HTMLDivElement | null)[]>([]);
  const pos = useRef(0);
  const aim = useRef<number | null>(null); // where a ‹ › click is heading; null = turning on its own
  const turn = (by: number) => { aim.current = Math.round(aim.current ?? pos.current) + by; };
  const shown = repeatToFill(packs, MIN_ON_RING);
  const n = shown.length;

  useEffect(() => {
    const box = stage.current;
    if (!box || n === 0) return;
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const packMs = (loopSeconds(seconds) * 1000) / RING_SLOTS; // one pack passes the front in this time
    let hovered = false, held = false, keyed = false, visible = true, frame = 0, last = 0;
    const draw = () => items.current.forEach((el, i) => { if (el) Object.assign(el.style, ringStyle(ringPlace(i, pos.current, n))); });
    const tick = (now: number) => {
      const dt = last ? Math.min(now - last, 100) : 0;
      last = now;
      if (aim.current !== null) {
        pos.current += (aim.current - pos.current) * Math.min(1, dt / 140);
        if (Math.abs(aim.current - pos.current) < 0.003) { pos.current = aim.current; aim.current = null; }
      } else if (!hovered && !held && !keyed && !still) {
        pos.current += dt / packMs;
      }
      draw();
      frame = visible ? requestAnimationFrame(tick) : 0;
    };
    const start = () => { if (!frame) { last = 0; frame = requestAnimationFrame(tick); } };
    const on: [string, (e: Event) => void][] = [
      ['pointerenter', (e) => { if ((e as PointerEvent).pointerType === 'mouse') hovered = true; }],
      ['pointerleave', () => { hovered = false; held = false; }],
      // a finger held on the ring pauses it (a quick tap on ‹ › still just turns it)
      ['pointerdown', (e) => { if ((e as PointerEvent).pointerType !== 'mouse') held = true; }],
      ['pointerup', () => { held = false; }],
      ['pointercancel', () => { held = false; }],
      // keyboard focus only: a mouse click also focuses ‹ ›, and that must not stop the ring until a click elsewhere
      ['focusin', (e) => { keyed = (e.target as Element).matches?.(':focus-visible') ?? false; }],
      ['focusout', () => { keyed = false; }],
    ];
    on.forEach(([k, f]) => box.addEventListener(k, f));
    // Off screen: no drawing at all (saves the phone's battery); back on screen: carries on where it was
    const seen = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) start(); });
    seen.observe(box);
    start();
    return () => {
      cancelAnimationFrame(frame);
      seen.disconnect();
      on.forEach(([k, f]) => box.removeEventListener(k, f));
    };
  }, [n, seconds]);

  if (n === 0) return null;
  const spin = 'absolute top-1/2 z-[300] grid h-12 w-12 -translate-y-1/2 place-items-center rounded-full border border-site-line bg-site-bg pb-1 text-3xl leading-none text-site-navy shadow-site transition hover:border-site-accent hover:bg-site-accent hover:text-site-on-accent';
  return (
    <div className="relative isolate min-w-0" role="region" aria-label="Packs we make for our clients">
      {/* container-type: the packs' places are in cqw/cqh, shares of this box */}
      <div ref={stage} className="relative h-[clamp(300px,33vw,480px)] [container-type:size]">
        {/* the soft shadow the ring stands on */}
        <div className="absolute inset-x-[4%] bottom-[4%] h-16 rounded-[50%]" style={{ background: `radial-gradient(ellipse, ${SHADOW}, transparent 70%)` }} aria-hidden="true" />
        {shown.map((p, i) => (
          <div
            key={i}
            ref={(el) => { items.current[i] = el; }}
            style={ringStyle(ringPlace(i, 0, n))}
            className="absolute left-1/2 top-[46%] -ml-[clamp(45px,6.5vw,100px)] -mt-[clamp(99px,14.3vw,220px)] flex h-[clamp(122px,17.5vw,270px)] w-[clamp(90px,13vw,200px)] items-end justify-center will-change-transform"
            aria-hidden={i >= packs.length || undefined}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- an uploaded photo, already made smaller on upload */}
            <img
              src={p.photo}
              alt={i >= packs.length ? '' : `${p.name}${p.client ? `, made for ${p.client}` : ''}`}
              className="max-h-full max-w-full object-contain"
              style={{ filter: `drop-shadow(0 14px 14px ${SHADOW})` }}
            />
          </div>
        ))}
        <button type="button" onClick={() => turn(-1)} aria-label="Turn left" className={`${spin} left-0`}>‹</button>
        <button type="button" onClick={() => turn(1)} aria-label="Turn right" className={`${spin} right-0`}>›</button>
      </div>
    </div>
  );
}
