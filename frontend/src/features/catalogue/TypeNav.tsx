// The new website look: "Types of this product" (type_nav): the other products of the same category, as links, with
// this one marked. Fewer than two: nothing to choose between, so nothing is shown. A big category shows at most
// MAX links (always including this product) and a link to the category page for all of them. As in the catalogue design
// (7 Dec 2026): a tile per product with its photo, four to a row (two on phones), this one marked gold.
import Image from 'next/image';
import Link from 'next/link';
import type { Product } from './api';
import { imageOf, isUploaded } from './catalogue';

const MAX = 12;

type Props = { current: string; products: Product[]; category: string; categorySlug: string };

export default function TypeNav({ current, products, category, categorySlug }: Props) {
  if (products.length < 2) return null;
  const first = products.slice(0, MAX);
  const shown = first.some((p) => p.slug === current) || products.length <= MAX
    ? first
    : [...first.slice(0, MAX - 1), ...products.filter((p) => p.slug === current)];
  return (
    <nav aria-label={`Other ${category} products`} className="space-y-3">
      <h2 className="sr-only">More {category}</h2>
      <ul className="grid list-none grid-cols-2 gap-2.5 p-0 lg:grid-cols-4">
        {shown.map((p) => {
          const img = imageOf(p);
          return (
            <li key={p.slug} className="flex min-w-0">
              <Link
                href={`/products/${p.slug}`}
                aria-current={p.slug === current ? 'page' : undefined}
                className="flex w-full min-w-0 items-center gap-3 rounded-[14px] border border-site-line bg-site-card p-2 text-[15px] font-bold leading-tight text-site-navy no-underline hover:border-site-gold aria-[current=page]:border-site-accent aria-[current=page]:shadow-[inset_0_0_0_2px_rgb(var(--site-accent))] max-sm:gap-2 max-sm:text-sm"
              >
                {img
                  ? <Image src={img} unoptimized={isUploaded(img)} alt="" width={52} height={52} className="h-[52px] w-[52px] flex-none rounded-[9px] object-cover max-sm:h-[42px] max-sm:w-[42px]" />
                  : <span aria-hidden="true" className="h-[52px] w-[52px] flex-none rounded-[9px] bg-site-cream max-sm:h-[42px] max-sm:w-[42px]" />}
                <span className="min-w-0">{p.name}</span>
              </Link>
            </li>
          );
        })}
      </ul>
      {products.length > shown.length && (
        <Link href={`/categories/${categorySlug}`} className="text-sm font-semibold text-site-rust underline">
          All {products.length} {category} products
        </Link>
      )}
    </nav>
  );
}
