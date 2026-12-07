import type { Metadata } from 'next';
import type { Category, Product } from '@/features/catalogue';
import { EnquiryButton } from '@/features/enquiry';
import { serverGet, siteUi, SITE_UI_FALLBACK, texts } from '@/shared/lib/api';
import { CategoryTiles, FeaturedRing, MIN_TILES, ProductList, ProductTabs, bestSellers, pageSize, positive, shelves } from '@/features/catalogue';
import { PageBlocks, clientPacks, orderBlocks, packsOf, siteLayout } from '@/features/website-builder';
import { ClientPacksGrid } from '@/features/showcase';
import Container from '@/shared/ui/site/Container';

// Admin > Website > Text & SEO "Products: page title / description" (R100.ii: saved but never read before).
// absolute: the saved title is the whole title (it already says "| KJS India").
export async function generateMetadata(): Promise<Metadata> {
  const t = await texts();
  return {
    title: t['seo.products.title'] ? { absolute: t['seo.products.title'] } : 'Products',
    description: t['seo.products.description'] || undefined,
  };
}

/** The products list can't be shown (the API can't be reached, or nothing published yet): say so, offer the catalogue */
function NoList({ down }: { down: boolean }) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-site border border-site-line bg-site-card p-6">
      <p className="font-semibold text-site-navy">{down ? 'Our product list is not available right now.' : 'Our detailed product list is being published.'}</p>
      <p className="text-sm text-site-ink">Tell us what you need and we will send the catalogue and price sheet.</p>
      <EnquiryButton label="Request catalogue" source="price_sheet" title="Request our catalogue" />
    </div>
  );
}

/** The page (the new look, D6): the "products" sections in the Website builder's order. The API being
 *  down never makes this page an error: the list is then replaced by a short notice with the catalogue request. */
async function NewProducts({ size, ringSeconds }: { size: number; ringSeconds: number }) {
  const [categories, products, layout, packs] = await Promise.all([
    serverGet<Category[]>('/public/categories').catch(() => undefined),
    serverGet<Product[]>('/public/products').catch(() => undefined),
    siteLayout(),
    clientPacks(),
  ]);
  const down = categories === undefined || products === undefined;
  const all = shelves(categories, products);
  const stocked = all.filter((s) => s.products.length > 0);
  const best = bestSellers(products);
  // The ring: the best sellers, or every product when none is marked (as in the catalogue design)
  const ring = best.length ? best : stocked.flatMap((x) => x.products);
  // "Coffee we pack": each category's own client packs (Admin > Website builder > Client packs, its category)
  const packShelves = all.map((x) => ({ category: x.category, packs: packsOf(packs, x.category.slug) })).filter((x) => x.packs.length);
  const blocks: Record<string, () => React.ReactNode> = {
    product_tabs: () => <ProductTabs active="all" />,
    // Named for what it shows: marked best sellers, or (none marked) the whole range
    ...(ring.length ? { featured_ring: () => <FeaturedRing products={ring} seconds={ringSeconds} title={best.length ? 'Best sellers' : 'Our products'} /> } : {}),
    // No product list (the API failed for it): no tiles, or every category would say "Made to order"
    // Two or more categories only (CategoryTiles shows nothing below that): counted as shown otherwise, a page with only
    // tabs + tiles saved would never fall back to the lists, and show no products at all
    ...(all.length >= MIN_TILES && products !== undefined ? { category_tiles: () => <CategoryTiles shelves={all} /> } : {}),
    ...(stocked.length ? {
      product_lists: lists,
    } : {}),
    ...(packShelves.length ? {
      client_packs: () => (
        <div className="space-y-10">
          {packShelves.map((x) => <ClientPacksGrid key={x.category.slug} packs={x.packs} title={`${x.category.name} we pack`} id={`packs-${x.category.slug}`} />)}
        </div>
      ),
    } : {}),
  };
  const shownNames = orderBlocks(layout.products, blocks);
  const onlyTabs = shownNames.length > 0 && shownNames.every((n) => n === 'product_tabs');
  function lists() {
    return (
        <div className="space-y-10">
          {stocked.map((s) => (
            <section key={s.category.slug} aria-labelledby={`list-${s.category.slug}`} className="space-y-4">
              <h2 id={`list-${s.category.slug}`} className="text-2xl font-bold text-site-navy">{s.category.name}</h2>
              <ProductList products={s.products} pageSize={size} label={`${s.category.name} products`} />
            </section>
          ))}
        </div>
    );
  }
  return (
    <Container className="space-y-10 py-8 md:py-10">
      {/* Small, as in the catalogue design: the tabs and the ring carry the page; the h1 still names it */}
      <h1 className="text-2xl font-extrabold text-site-navy md:text-3xl">Our product range</h1>
      {/* Nothing of the saved list has anything to show: the product lists (or the notice below) */}
      <PageBlocks page="products" layout={layout} blocks={blocks} fallback={stocked.length ? lists() : null} />
      {/* The tabs alone aren't content: with products published but no saved section showing any, the lists follow */}
      {stocked.length > 0 && onlyTabs && lists()}
      {/* No list to show: a notice in its place (the tabs and tiles above still show what they can) */}
      {stocked.length === 0 && <NoList down={down} />}
    </Container>
  );
}

export default async function ProductsPage() {
  const ui = await siteUi();
  return <NewProducts size={pageSize(ui.products_page_size)} ringSeconds={positive(ui.featured_ring_seconds, SITE_UI_FALLBACK.featured_ring_seconds!)} />;
}
