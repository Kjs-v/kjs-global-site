import type { Metadata } from 'next';
import { CategoryGrid, ProductCard, type Category, type Product, imageOf } from '@/features/catalogue';
import { EnquiryButton } from '@/features/enquiry';
import Reveal from '@/shared/ui/Reveal';
import { serverGet, siteUi, SITE_UI_FALLBACK, texts } from '@/shared/lib/api';
import { CategoryTiles, FeaturedRing, ProductList, ProductTabs, bestSellers, pageSize, positive, shelves } from '@/features/catalogue';
import { PageBlocks, orderBlocks, siteLayout } from '@/features/website-builder';
import Container from '@/shared/ui/site/Container';
import Eyebrow from '@/shared/ui/site/Eyebrow';

// Admin > Website > Text & SEO "Products: page title / description" (R100.ii: saved but never read before).
// absolute: the saved title is the whole title (it already says "| KJS India").
export async function generateMetadata(): Promise<Metadata> {
  const t = await texts();
  return {
    title: t['seo.products.title'] ? { absolute: t['seo.products.title'] } : 'Products',
    description: t['seo.products.description'] || undefined,
  };
}

/** The first product picture of each category, for the category cards. */
function firstImages(products: Product[]): Record<string, string> {
  const out: Record<string, string> = {};
  for (const p of products) {
    const img = imageOf(p);
    if (img && !out[p.category_slug]) out[p.category_slug] = img;
  }
  return out;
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

/** The new look (site_ui.ini new_look, D6): the "products" sections in the Website builder's order. The API being
 *  down never makes this page an error: the list is then replaced by a short notice with the catalogue request. */
async function NewProducts({ size, ringSeconds }: { size: number; ringSeconds: number }) {
  const [categories, products, layout] = await Promise.all([
    serverGet<Category[]>('/public/categories').catch(() => undefined),
    serverGet<Product[]>('/public/products').catch(() => undefined),
    siteLayout(),
  ]);
  const down = categories === undefined || products === undefined;
  const all = shelves(categories, products);
  const stocked = all.filter((s) => s.products.length > 0);
  const best = bestSellers(products);
  const blocks: Record<string, () => React.ReactNode> = {
    product_tabs: () => <ProductTabs active="all" />,
    ...(best.length ? { featured_ring: () => <FeaturedRing products={best} seconds={ringSeconds} /> } : {}),
    // No product list (the API failed for it): no tiles, or every category would say "Made to order"
    ...(all.length && products !== undefined ? { category_tiles: () => <CategoryTiles shelves={all} /> } : {}),
    ...(stocked.length ? {
      product_lists: lists,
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
    <Container className="space-y-10 py-12">
      <div>
        <Eyebrow>Products</Eyebrow>
        <h1 className="mt-2 text-3xl font-extrabold text-site-navy md:text-4xl">Our product range</h1>
      </div>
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
  if (ui.new_look)
    return <NewProducts size={pageSize(ui.products_page_size)} ringSeconds={positive(ui.featured_ring_seconds, SITE_UI_FALLBACK.featured_ring_seconds!)} />;
  const [categories, products] = await Promise.all([
    serverGet<Category[]>('/public/categories'),
    serverGet<Product[]>('/public/products'),
  ]);

  return (
    <div className="mx-auto max-w-7xl space-y-10 px-4 py-12">
      <div>
        <p className="eyebrow">Products</p>
        <h1 className="mt-2 text-3xl font-bold">Our product range</h1>
        <p className="mt-2 text-slate-600">Choose a category, or ask us for the full catalogue.</p>
      </div>
      <CategoryGrid categories={categories ?? []} images={firstImages(products ?? [])} />
      {products && products.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {/* Cards pop in, row by row, every time they scroll into view (down or up) */}
          {products.map((p) => (
            <Reveal key={p.id} stagger repeat className="flex">
              <ProductCard p={p} />
            </Reveal>
          ))}
        </div>
      ) : (
        <div className="card flex flex-col items-start gap-3 p-6">
          <p className="font-semibold">Our detailed product list is being published.</p>
          <p className="text-sm text-slate-600">Tell us what you need and we will send the catalogue and price sheet.</p>
          <EnquiryButton label="Request catalogue" source="price_sheet" title="Request our catalogue" />
        </div>
      )}
    </div>
  );
}
