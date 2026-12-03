// The new website look: "Types of this product" (type_nav): the other products of the same category, as links, with
// this one marked. Fewer than two: nothing to choose between, so nothing is shown.
import Link from 'next/link';
import type { Product } from './api';

export default function TypeNav({ current, products, category }: { current: string; products: Product[]; category: string }) {
  if (products.length < 2) return null;
  return (
    <nav aria-label={`Other ${category} products`} className="space-y-3">
      <h2 className="text-lg font-bold text-site-navy">More {category}</h2>
      <ul className="flex list-none flex-wrap gap-2 p-0">
        {products.map((p) => (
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
    </nav>
  );
}
