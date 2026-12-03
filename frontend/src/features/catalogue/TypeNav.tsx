// The new website look: "Types of this product" (type_nav): the other products of the same category, as links, with
// this one marked. Fewer than two: nothing to choose between, so nothing is shown. A big category shows at most
// MAX links (always including this product) and a link to the category page for all of them.
import Link from 'next/link';
import type { Product } from './api';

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
      <h2 className="text-lg font-bold text-site-navy">More {category}</h2>
      <ul className="flex list-none flex-wrap gap-2 p-0">
        {shown.map((p) => (
          <li key={p.slug}>
            <Link
              href={`/products/${p.slug}`}
              aria-current={p.slug === current ? 'page' : undefined}
              className={`inline-flex min-h-11 items-center rounded-full px-4 text-sm font-semibold no-underline ${p.slug === current ? 'bg-site-navy text-site-bg' : 'border border-site-line bg-site-card text-site-navy hover:border-site-gold'}`}
            >
              {p.name}
            </Link>
          </li>
        ))}
      </ul>
      {products.length > shown.length && (
        <Link href={`/categories/${categorySlug}`} className="text-sm font-semibold text-site-rust underline">
          All {products.length} {category} products
        </Link>
      )}
    </nav>
  );
}
