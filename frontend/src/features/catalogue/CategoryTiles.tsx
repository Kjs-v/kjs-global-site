// The new website look: one tile per top-level category (category_tiles): up to 4 product photos, the name, how many
// products. A category with no photos yet shows its name; one with no products says "Made to order".
import Image from 'next/image';
import Link from 'next/link';
import { imageOf, isUploaded } from './catalogue';
import type { Shelf } from './shelves';

/** Fewer categories than this: no tiles (coffee only today), as in the catalogue design; the list follows straight away.
 *  The products page uses the same number to know whether the tiles section shows anything. */
export const MIN_TILES = 2;

export default function CategoryTiles({ shelves }: { shelves: Shelf[] }) {
  if (shelves.length < MIN_TILES) return null;
  return (
    <section aria-labelledby="tiles-title" className="space-y-4">
      <h2 id="tiles-title" className="text-2xl font-bold text-site-navy">Categories</h2>
      <ul className="grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4">
        {shelves.map(({ category: c, products }) => {
          const photos = products.map(imageOf).filter((x): x is string => !!x).slice(0, 4);
          return (
            <li key={c.slug} className="flex">
              <Link href={`/categories/${c.slug}`} className="group flex w-full flex-col rounded-site border border-site-line bg-site-card p-3 no-underline shadow-site hover:border-site-gold">
                {photos.length ? (
                  <div className="grid grid-cols-2 gap-1.5">
                    {photos.map((src, i) => (
                      <Image key={i} src={src} unoptimized={isUploaded(src)} alt="" width={160} height={120} className="aspect-[4/3] w-full rounded-md bg-site-cream object-contain" />
                    ))}
                  </div>
                ) : (
                  <div className="flex aspect-[2/1] items-center justify-center rounded-md bg-site-cream text-sm font-semibold text-site-muted">{c.name}</div>
                )}
                <div className="flex items-baseline justify-between gap-2 px-1 pt-3">
                  <h3 className="font-bold text-site-navy group-hover:text-site-rust">{c.name}</h3>
                  <span className="text-xs font-semibold text-site-muted">
                    {products.length ? `${products.length} product${products.length === 1 ? '' : 's'}` : 'Made to order'}
                  </span>
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
