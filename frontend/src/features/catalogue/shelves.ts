// The new website look's product pages (D6): products grouped by top-level category (pure, tests/lib.test.mjs).
import { SITE_UI_FALLBACK } from '@/shared/lib/api';
import type { Category, Product } from './api';

export type Shelf = { category: Category; products: Product[] };

/** One shelf per top-level category that is shown, in the API's order: its own products and those of the categories
 *  inside it (config/catalogue.ini groups). A product whose category isn't shown (hidden, or unknown) is left out.
 *  The count shown on a tile is the shelf's length, so the tile, its photos and its list never disagree. */
export function shelves(categories: Category[] | null | undefined, products: Product[] | null | undefined): Shelf[] {
  const cats = Array.isArray(categories) ? categories : [];
  const known = new Map(cats.map((c) => [c.slug, c]));
  const topOf = (slug: string): string | null => {
    const c = known.get(slug);
    if (!c) return null;
    return c.parent && known.has(c.parent) ? c.parent : c.slug;
  };
  const out = new Map<string, Product[]>(cats.filter((c) => !c.parent || !known.has(c.parent)).map((c) => [c.slug, []]));
  for (const p of Array.isArray(products) ? products : []) {
    const top = topOf(p?.category_slug);
    if (top && out.has(top)) out.get(top)!.push(p);
  }
  return [...out].map(([slug, list]) => ({ category: known.get(slug)!, products: list }));
}

/** The best sellers (Admin > Products "Best seller"), each once. */
export function bestSellers(products: Product[] | null | undefined): Product[] {
  const seen = new Set<string>();
  return (Array.isArray(products) ? products : []).filter((p) => p?.is_best_seller && !seen.has(p.slug) && (seen.add(p.slug), true));
}

/** A setting that must be a positive number (seconds, a count): the value, or `fallback` when it can't be one. The
 *  range is the backend's (site_ui.ini); the fallback comes from SITE_UI_FALLBACK, its only copy in the frontend. */
export function positive(n: unknown, fallback: number | undefined, whole = false): number {
  const ok = typeof n === 'number' && Number.isFinite(n) && n > 0 && (!whole || Number.isInteger(n));
  return ok ? n : fallback ?? 1;
}

/** How many products show before "Show more" (site_ui.ini products_page_size). */
export const pageSize = (n: unknown): number => positive(n, SITE_UI_FALLBACK.products_page_size, true);
