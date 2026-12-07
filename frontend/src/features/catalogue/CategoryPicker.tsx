'use client';
// Admin > All Products: "Categories on the website", as in the catalogue design (7 Dec 2026). A tick per category
// (ticked = shown on the website; subcategories indented, with their own tick), "All categories" at the top, and beside
// it "Visitors now see": a tile per top-level category the website really shows, counted like the website (shown
// products only, its shown subcategories included) with the first such product's photo. Each tick
// is saved at once (the page's onSet); a subcategory ticked inside a hidden parent stays hidden, and says so.
import Image from 'next/image';
import Link from 'next/link';
import { useEffect, useRef } from 'react';
import type { AdminCategory, Product } from './api';
import { imageOf, isUploaded } from './catalogue';

// The admin's product rows (they also say whether the product itself is shown)
type Shown = Pick<Product, 'image_path' | 'category_slug'> & Partial<Pick<Product, 'photo_url'>> & { is_active: boolean };
type Props = {
  cats: AdminCategory[]; products: Shown[]; busy: boolean;
  /** Switch these categories on or off (one request each), then reload */
  onSet: (list: AdminCategory[], on: boolean) => void;
};

const plural = (n: number) => `${n} product${n === 1 ? '' : 's'}`;

export default function CategoryPicker({ cats, products, busy, onSet }: Props) {
  const allOn = cats.length > 0 && cats.every((c) => c.is_active);
  const someOn = cats.some((c) => c.is_active);
  const all = useRef<HTMLInputElement>(null);
  // "All categories" half-ticked when some are on (a checkbox can only show that through code)
  useEffect(() => { if (all.current) all.current.indeterminate = someOn && !allOn; }, [someOn, allOn]);
  // What the website shows: top-level categories (a shown subcategory is inside its parent's tile, as on the site)
  const visible = cats.filter((c) => c.visible && !c.parent);
  /** The products a visitor sees in this tile: shown products of the category and of its shown subcategories */
  const shownIn = (c: AdminCategory) => {
    const slugs = new Set([c.slug, ...cats.filter((x) => x.parent === c.slug && x.visible).map((x) => x.slug)]);
    return products.filter((p) => p.is_active && slugs.has(p.category_slug));
  };
  const row = 'flex min-h-[54px] cursor-pointer items-center gap-3.5 px-5 py-1.5 hover:bg-[#1d2a44] focus-within:outline focus-within:outline-[3px] focus-within:-outline-offset-[3px] focus-within:outline-amber-500';
  const box = 'h-[22px] w-[22px] flex-none accent-[#f4b952] disabled:cursor-not-allowed';
  return (
    <section aria-labelledby="cats-title" className="card space-y-4 p-5">
      <div>
        <h2 id="cats-title" className="text-lg font-semibold">Categories on the website</h2>
        <p className="text-sm text-slate-500">Tick the categories that visitors can see. Only ticked categories appear on the home page and in Products.</p>
      </div>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
        <fieldset className="m-0 min-w-0 rounded-2xl border-0 bg-[#111b2e] py-2 text-[#f5f7fb]" disabled={busy}>
          <legend className="sr-only">Categories</legend>
          <label className={`${row} mb-1.5 border-b border-[#2a3850] font-bold`}>
            <input ref={all} type="checkbox" className={box} checked={allOn} onChange={() => onSet(cats.filter((c) => c.is_active === allOn), !allOn)} />
            <span>All categories</span>
          </label>
          {cats.map((c) => {
            const parent = cats.find((x) => x.slug === c.parent);
            return (
              <label key={c.id} className={`${row} ${c.is_active ? 'bg-[#24385a]' : ''} ${c.parent ? 'pl-10' : ''}`}>
                <input type="checkbox" className={box} checked={c.is_active} onChange={() => onSet([c], !c.is_active)} />
                <span className="min-w-0">
                  {c.name}
                  {c.is_active && !c.visible && parent && <span className="block text-xs text-[#b5c1d3]">Hidden while {parent.name} is hidden</span>}
                </span>
                <small className="ml-auto whitespace-nowrap text-sm text-[#b5c1d3]">{plural(c.product_count)}</small>
              </label>
            );
          })}
        </fieldset>
        <div className="min-w-0">
          <h3 className="mb-3.5 text-xl font-bold">{visible.length ? 'Visitors now see' : 'Visitors see no products'}</h3>
          {visible.length > 0 && (
            <ul className="mb-4 grid list-none grid-cols-[repeat(auto-fill,minmax(min(100%,200px),1fr))] gap-3 p-0">
              {visible.map((c) => {
                const seen = shownIn(c);
                const img = seen.map(imageOf).find((x): x is string => !!x) ?? null;
                return (
                  <li key={c.id} className="overflow-hidden rounded-xl border border-slate-200 bg-white">
                    {img
                      ? <Image src={img} unoptimized={isUploaded(img)} alt="" width={200} height={113} className="aspect-video w-full object-cover" />
                      : <span className="grid aspect-video place-items-center bg-slate-100 text-sm text-slate-500">No photo yet</span>}
                    <b className="block px-3.5 pt-2.5">{c.name}</b>
                    <span className="block px-3.5 pb-3 text-sm text-slate-500">{seen.length} shown</span>
                  </li>
                );
              })}
            </ul>
          )}
          <p className="text-sm text-slate-500" role="status">{busy ? 'Saving…' : 'Changes are saved at once; the website shows them within a minute.'}</p>
          <Link href="/products" target="_blank" className="btn-dark mt-3 inline-flex">Open the products page</Link>
        </div>
      </div>
    </section>
  );
}
