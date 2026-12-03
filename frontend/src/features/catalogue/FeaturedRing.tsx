// The new website look: the best sellers (Admin > Products "Best seller") sliding slowly in a loop (featured_ring).
// The same CSS loop as the pack carousel (shells/site/tokens.css .site-slide): drawn twice, no seam, paused on hover
// with a pointer or on keyboard focus; reduced motion: a still row to scroll sideways.
import { repeatToFill } from '@/features/showcase';
import type { Product } from './api';
import SiteProductCard from './SiteProductCard';

const MIN_PER_COPY = 6; // a card is 240 px + 24 px: 6 fill a 1600 px strip

export default function FeaturedRing({ products, seconds }: { products: Product[]; seconds: number }) {
  if (products.length === 0) return null;
  const shown = repeatToFill(products, MIN_PER_COPY);
  const row = (copy: boolean) => shown.map((p, i) => {
    const extra = copy || i >= products.length; // a repeat: hidden from screen readers and the keyboard
    return (
      <div key={`${copy ? 'b' : 'a'}${i}`} aria-hidden={extra || undefined} inert={extra || undefined} className="mr-6 flex w-60 shrink-0">
        <SiteProductCard p={p} />
      </div>
    );
  });
  return (
    <section aria-labelledby="featured-title" className="space-y-4">
      <h2 id="featured-title" className="text-2xl font-bold text-site-navy">Best sellers</h2>
      <div className="site-slide-box overflow-hidden" role="region" aria-label="Best sellers, sliding" tabIndex={0}>
        <div className="site-slide flex w-max" style={{ '--site-slide-s': `${seconds > 0 ? seconds : 40}s` } as React.CSSProperties}>
          {row(false)}
          {row(true)}
        </div>
      </div>
    </section>
  );
}
