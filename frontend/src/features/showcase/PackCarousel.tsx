'use client';
// The new home page: the packs we make for clients (Admin > Website builder > Client packs) on a turning ring, as in
// the catalogue design (7 Dec 2026). The front pack is big and in front; the others get smaller and fainter towards
// the back. One full turn takes `seconds` (site_ui.ini pack_carousel_seconds). ‹ › turn it by one pack.
// It stops while the mouse is over it, while it is off screen, and for visitors who ask for less motion (then only
// the buttons turn it). The packs are plain <img>: they're in the page from the server, so the ring is never empty.
import { useEffect, useRef } from 'react';
import type { PublicPack } from '@/features/website-builder';
import { loopSeconds, repeatToFill, ringPlace } from './showcase';

// Fewer packs than this are repeated (in whole rounds), so the ring always looks full
const MIN_ON_RING = 10;

export default function PackCarousel({ packs, seconds }: { packs: PublicPack[]; seconds: number }) {
  const stage = useRef<HTMLDivElement>(null);
  const items = useRef<(HTMLDivElement | null)[]>([]);
  const aim = useRef<number | null>(null); // where a ‹ › click is heading; null = turning on its own
  const turn = (by: number) => { aim.current = Math.round(aim.current ?? posRef.current) + by; };
  const posRef = useRef(0);
  const shown = repeatToFill(packs, MIN_ON_RING);
  const n = shown.length;

  useEffect(() => {
    const box = stage.current;
    if (!box || n === 0) return;
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const fullTurnMs = loopSeconds(seconds) * 1000;
    let hovered = false, visible = true, frame = 0, last = 0;
    const draw = () => {
      const w = box.clientWidth * 0.4, h = box.clientHeight * 0.16;
      items.current.forEach((el, i) => {
        if (!el) return;
        const p = ringPlace(i, posRef.current, n);
        el.style.transform = `translate3d(${p.x * w}px, ${p.y * h}px, 0) scale(${p.scale})`;
        el.style.opacity = String(p.opacity);
        el.style.visibility = p.hidden ? 'hidden' : 'visible';
        el.style.zIndex = String(p.z);
      });
    };
    const tick = (now: number) => {
      const dt = last ? Math.min(now - last, 100) : 0;
      last = now;
      if (aim.current !== null) {
        posRef.current += (aim.current - posRef.current) * Math.min(1, dt / 140);
        if (Math.abs(aim.current - posRef.current) < 0.003) { posRef.current = aim.current; aim.current = null; }
      } else if (!hovered && !still) {
        posRef.current += (dt * n) / fullTurnMs;
      }
      draw();
      frame = visible ? requestAnimationFrame(tick) : 0;
    };
    const start = () => { if (!frame) { last = 0; frame = requestAnimationFrame(tick); } };
    const enter = (e: PointerEvent) => { hovered = e.pointerType === 'mouse'; };
    const leave = () => { hovered = false; };
    box.addEventListener('pointerenter', enter);
    box.addEventListener('pointerleave', leave);
    // Off screen: no drawing at all (saves the phone's battery); back on screen: carries on where it was
    const seen = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) start(); });
    seen.observe(box);
    draw();
    start();
    return () => {
      cancelAnimationFrame(frame);
      seen.disconnect();
      box.removeEventListener('pointerenter', enter);
      box.removeEventListener('pointerleave', leave);
    };
  }, [n, seconds]);

  if (n === 0) return null;
  const spin = 'absolute top-1/2 z-[300] grid h-12 w-12 -translate-y-1/2 place-items-center rounded-full border border-site-line bg-site-bg pb-1 text-3xl leading-none text-site-navy shadow-site transition hover:border-site-accent hover:bg-site-accent hover:text-site-on-accent';
  return (
    <div className="relative isolate min-w-0" role="region" aria-label="Packs we make for our clients">
      <div ref={stage} className="relative h-[clamp(300px,33vw,480px)]">
        {/* the soft shadow the ring stands on */}
        <div className="absolute inset-x-[4%] bottom-[4%] h-16 rounded-[50%] bg-[radial-gradient(ellipse,rgb(var(--site-navy)/0.18),transparent_70%)]" aria-hidden="true" />
        {shown.map((p, i) => (
          <div
            key={i}
            ref={(el) => { items.current[i] = el; }}
            className="absolute left-1/2 top-[46%] -ml-[clamp(45px,6.5vw,100px)] -mt-[clamp(99px,14.3vw,220px)] flex h-[clamp(122px,17.5vw,270px)] w-[clamp(90px,13vw,200px)] items-end justify-center will-change-transform"
            aria-hidden={i >= packs.length || undefined}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- an uploaded photo, already made smaller on upload */}
            <img
              src={p.photo}
              alt={i >= packs.length ? '' : `${p.name}${p.client ? `, made for ${p.client}` : ''}`}
              className="max-h-full max-w-full object-contain [filter:drop-shadow(0_14px_14px_rgb(var(--site-navy)/0.2))]"
            />
          </div>
        ))}
        <button type="button" onClick={() => turn(-1)} aria-label="Turn left" className={`${spin} left-0`}>‹</button>
        <button type="button" onClick={() => turn(1)} aria-label="Turn right" className={`${spin} right-0`}>›</button>
      </div>
    </div>
  );
}
