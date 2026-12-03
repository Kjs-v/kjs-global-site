// The new home page: the packs we make for clients (Admin > Website builder > Client packs), sliding slowly.
// CSS only (no browser code): the row is drawn twice and moves half its width, so the loop has no seam. Visitors who
// ask for less motion get a still row they can scroll sideways; hovering or focusing it pauses the slide.
import type { PublicPack } from '@/features/website-builder';
import { loopSeconds, repeatToFill } from './showcase';

// One copy of the row holds at least this many photos (a pack is 176 px + 24 px space: 8 fill a 1600 px strip)
const MIN_PER_COPY = 8;

export default function PackCarousel({ packs, seconds }: { packs: PublicPack[]; seconds: number }) {
  if (packs.length === 0) return null;
  // A few packs are repeated (in whole rounds); only the first round is described to screen readers
  const shown = repeatToFill(packs, MIN_PER_COPY);
  const row = (copy: boolean) => shown.map((p, i) => (
    // mr-6, not a gap on the track: each copy is then exactly half the track, so the -50% loop has no jump
    <figure key={`${copy ? 'b' : 'a'}${i}`} aria-hidden={copy || i >= packs.length || undefined} className="mr-6 flex w-36 shrink-0 flex-col items-center gap-2 sm:w-44">
      {/* The first copy loads at once (it slides in from outside the view: lazy ones popped in mid-slide); the second
          copy, off screen at first, loads lazily, so a long pack list doesn't fetch everything twice up front */}
      {/* eslint-disable-next-line @next/next/no-img-element -- an uploaded photo, already made smaller on upload */}
      <img src={p.photo} alt={copy || i >= packs.length ? '' : `${p.name}${p.client ? `, made for ${p.client}` : ''}`} loading={copy ? 'lazy' : undefined} className="h-36 w-full object-contain sm:h-44" />
      <figcaption className="text-center text-xs text-site-muted">{p.name}</figcaption>
    </figure>
  ));
  return (
    // tabIndex: keyboard users can reach it (pauses the slide; with reduced motion, scroll it with the arrow keys)
    <div className="site-slide-box overflow-hidden" aria-label="Packs we make for our clients" role="region" tabIndex={0}>
      <div className="site-slide flex w-max" style={{ '--site-slide-s': `${loopSeconds(seconds)}s` } as React.CSSProperties}>
        {row(false)}
        {row(true)}
      </div>
    </div>
  );
}
