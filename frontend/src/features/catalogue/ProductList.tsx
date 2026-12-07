'use client';
// The new website look: a list of product cards, `pageSize` at first (site_ui.ini products_page_size) and "Show all N"
// for the rest at once (the catalogue design, 7 Dec 2026; was "Show more" page by page).
// for the next ones. Every card is in the page's HTML (Google sees the whole list); the later ones are hidden from the
// first paint (no jump after loading), and shown by a <noscript> rule for a visitor without scripts.
import { useEffect, useRef, useState } from 'react';
import type { Product } from './api';
import SiteProductCard from './SiteProductCard';

type Props = { products: Product[]; pageSize: number; label: string };

// The class, not the `hidden` attribute: a `flex` class on the same element would win over the attribute
const LATER = 'site-later hidden';

export default function ProductList({ products, pageSize, label }: Props) {
  const [shown, setShown] = useState(() => Math.min(products.length, pageSize));
  // After "Show all": keyboard focus moves to the first card just shown (the button may be gone, and focus on
  // <body> would send the next Tab back to the top of the page)
  const list = useRef<HTMLUListElement>(null);
  const firstNew = useRef<number | null>(null);
  useEffect(() => {
    if (firstNew.current === null) return;
    (list.current?.children[firstNew.current]?.querySelector('a') as HTMLElement | null)?.focus();
    firstNew.current = null;
  }, [shown]);
  if (products.length === 0) return null;
  const more = products.length - shown;
  return (
    <div>
      {/* Without scripts: every card, and no "Show all" (it couldn't do anything) */}
      <noscript dangerouslySetInnerHTML={{ __html: '<style>.site-later{display:flex!important}.site-more{display:none!important}</style>' }} />
      <ul ref={list} className="grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4" aria-label={label}>
        {products.map((p, i) => (
          <li key={p.slug} className={i >= shown ? LATER : 'flex'}><SiteProductCard p={p} /></li>
        ))}
      </ul>
      {more > 0 && (
        <button
          type="button"
          onClick={() => { firstNew.current = shown; setShown(products.length); }}
          className="site-more mt-5 min-h-11 rounded-full border border-site-line bg-site-card px-5 text-sm font-bold text-site-navy hover:border-site-gold"
        >
          Show all {products.length}
        </button>
      )}
    </div>
  );
}
