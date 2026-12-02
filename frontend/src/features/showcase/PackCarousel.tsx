// The new home page: the packs we make for clients (Admin > Website builder > Client packs), sliding slowly.
// CSS only (no browser code): the row is drawn twice and moves half its width, so the loop has no seam. Visitors who
// ask for less motion get a still row they can scroll sideways; hovering or focusing it pauses the slide.
import type { PublicPack } from '@/features/website-builder';
import { loopSeconds } from './showcase';

export default function PackCarousel({ packs, seconds }: { packs: PublicPack[]; seconds: number }) {
  if (packs.length === 0) return null;
  const row = (copy: boolean) => packs.map((p, i) => (
    <figure key={`${copy ? 'b' : 'a'}${i}`} aria-hidden={copy || undefined} className="flex w-36 shrink-0 flex-col items-center gap-2 sm:w-44">
      {/* eslint-disable-next-line @next/next/no-img-element -- an uploaded photo, already made smaller on upload */}
      <img src={p.photo} alt={copy ? '' : `${p.name}${p.client ? `, made for ${p.client}` : ''}`} loading="lazy" className="h-36 w-full object-contain sm:h-44" />
      <figcaption className="text-center text-xs text-site-muted">{p.name}</figcaption>
    </figure>
  ));
  return (
    <div className="site-slide-box overflow-hidden" aria-label="Packs we make for our clients" role="region">
      <div className="site-slide flex w-max gap-6" style={{ '--site-slide-s': `${loopSeconds(seconds)}s` } as React.CSSProperties}>
        {row(false)}
        {row(true)}
      </div>
    </div>
  );
}
