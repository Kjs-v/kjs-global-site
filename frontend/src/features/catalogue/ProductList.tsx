'use client';
// The new website look: a list of product cards, `pageSize` at first (site_ui.ini products_page_size) and "Show more"
// for the next ones. Without JavaScript every card is in the page (the button only hides the rest), so Google and a
// visitor without scripts still see the whole list.
import { useEffect, useState } from 'react';
import type { Product } from './api';
import SiteProductCard from './SiteProductCard';

type Props = { products: Product[]; pageSize: number; label: string };

export default function ProductList({ products, pageSize, label }: Props) {
  const [shown, setShown] = useState(products.length);
  // After the page loads: only the first `pageSize`, the rest behind "Show more"
  useEffect(() => setShown(Math.min(products.length, pageSize)), [products.length, pageSize]);
  if (products.length === 0) return null;
  const more = products.length - shown;
  return (
    <div>
      <ul className="grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4" aria-label={label}>
        {products.map((p, i) => (
          <li key={p.slug} hidden={i >= shown} className="flex"><SiteProductCard p={p} /></li>
        ))}
      </ul>
      {more > 0 && (
        <button
          type="button"
          onClick={() => setShown((n) => Math.min(products.length, n + pageSize))}
          className="mt-5 min-h-11 rounded-full border border-site-line bg-site-card px-5 text-sm font-bold text-site-navy hover:border-site-gold"
        >
          Show more ({more} more)
        </button>
      )}
    </div>
  );
}
