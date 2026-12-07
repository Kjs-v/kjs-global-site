// A category page (the new look, D6). No gate on browsing (backlog D3): the form only opens on an action.
import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { EnquiryButton } from '@/features/enquiry';
import type { Category, Product } from '@/features/catalogue';
import { serverGetFresh, siteUi } from '@/shared/lib/api';
import { ProductList, ProductTabs, pageSize } from '@/features/catalogue';
import { ClientPacksGrid } from '@/features/showcase';
import { PageBlocks, clientPacks, orderBlocks, packsOf, siteLayout } from '@/features/website-builder';
import Container from '@/shared/ui/site/Container';

// Next 15+: params arrive as a Promise.
type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  // The API not answering: the default title, never an error page (the page itself shows a notice)
  const c = await serverGetFresh<Category>(`/public/categories/${encodeURIComponent(slug)}`).catch(() => null);
  return c ? { title: `${c.name} contract manufacturing`, description: c.description } : {};
}

/** The page (the new look, D6): the "category" sections in the Website builder's order. A category the
 *  API says doesn't exist is a 404; the API not answering is a short notice (never a false "not found", never a 500). */
async function NewCategory({ slug, size }: { slug: string; size: number }) {
  const [category, products, allPacks, layout] = await Promise.all([
    serverGetFresh<Category>(`/public/categories/${encodeURIComponent(slug)}`).catch(() => undefined),
    serverGetFresh<Product[]>(`/public/products?category=${encodeURIComponent(slug)}`).catch(() => undefined),
    clientPacks(),
    siteLayout(),
  ]);
  // Only this category's packs (0046): a coffee page never shows a Horlicks jar
  const packs = packsOf(allPacks, slug);
  if (category === null) notFound();
  if (category === undefined) {
    return (
      <Container className="space-y-6 py-12">
        <ProductTabs active={null} />
        <h1 className="text-3xl font-extrabold text-site-navy">Product category</h1>
        <div className="flex flex-col items-start gap-3 rounded-site border border-site-line bg-site-card p-6">
          <p className="font-semibold text-site-navy">This category is not available right now. Please try again in a minute.</p>
          <EnquiryButton label="Request price sheet" source="price_sheet" title="Request price sheet" />
        </div>
      </Container>
    );
  }
  const list = products ?? [];
  const productList = () => list.length
    ? <ProductList products={list} pageSize={size} label={`${category.name} products`} />
    : (
      <div className="rounded-site border border-site-line bg-site-card p-6 text-sm text-site-ink">
        {products === undefined ? 'The product list is not available right now. ' : 'Products in this category are being added. '}
        Request the price sheet and our team will send the full list.
      </div>
    );
  const names = orderBlocks(layout.category, { product_tabs: 1, product_list: 1, ...(packs.length ? { client_packs: 1 } : {}) });
  const listOff = names.length > 0 && !names.includes('product_list');
  const blocks: Record<string, () => React.ReactNode> = {
    product_tabs: () => <ProductTabs active={null} />,
    product_list: productList,
    ...(packs.length ? { client_packs: () => <ClientPacksGrid packs={packs} /> } : {}),
  };
  return (
    <Container className="space-y-8 py-12">
      <nav className="text-sm text-site-muted" aria-label="Breadcrumb">
        <Link href="/products" className="hover:text-site-navy">Products</Link> / <span className="text-site-navy">{category.name}</span>
      </nav>
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <h1 className="text-3xl font-extrabold text-site-navy md:text-4xl">{category.name}</h1>
          {category.description && <p className="mt-2 max-w-2xl text-site-ink">{category.description}</p>}
        </div>
        <EnquiryButton label="Request price sheet" source="price_sheet" categorySlug={category.slug} title={`${category.name}: request price sheet`} />
      </div>
      {/* The product list is the page's purpose: shown even when the saved list leaves it out (after the rest) */}
      <PageBlocks page="category" layout={layout} blocks={blocks} fallback={productList()} />
      {listOff && productList()}
    </Container>
  );
}

export default async function CategoryPage({ params }: Props) {
  const { slug } = await params;
  const ui = await siteUi();
  return <NewCategory slug={slug} size={pageSize(ui.products_page_size)} />;
}
