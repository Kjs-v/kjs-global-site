// P3: Product page. Prices are not shown until KJS approves them (backlog I3 / D19).
import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { JsonLd } from '@/shells/site/JsonLd';
import { type Product, type PublicFile, imageOf, isUploaded, summary } from '@/features/catalogue';
import { features, serverGetFresh } from '@/shared/lib/api';
import { ProductIntro, TypeNav } from '@/features/catalogue';
import { ProductEnquiry } from '@/features/enquiry';
import { MoqFlow, PackPicker, hasPackData } from '@/features/packs';
import { PageBlocks, orderBlocks, siteLayout } from '@/features/website-builder';
import Container from '@/shared/ui/site/Container';

// Next 15+: params arrive as a Promise.
type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  // The API not answering: the default title, never an error page
  const p = await serverGetFresh<Product>(`/public/products/${encodeURIComponent(slug)}`).catch(() => null);
  return p ? { title: p.name, description: summary(p.description).slice(0, 160) } : {};
}

/** A pack list as the picker shows it: each entry once (case ignored; the API already does this, kept as a guard). */
const unique = (l: string[] | undefined) => {
  const seen = new Set<string>();
  return (l ?? []).filter((w) => !seen.has(w.toLowerCase()) && (seen.add(w.toLowerCase()), true)); // the first spelling stays
};

/** The page (the new look, D7): the "product" sections in the Website builder's order. The pack picker shows for a
 *  product with pack data (Admin > Products pack lists), its minimum order inside it ("your pack → 1 container"); the
 *  separate order steps (moq_flow) only for a product with a minimum order and no pack data. A
 *  section with nothing to show is left out. Unknown product → 404; the API not answering → a notice (never a 500). */
async function NewProduct({ slug }: { slug: string }) {
  const p = await serverGetFresh<Product>(`/public/products/${encodeURIComponent(slug)}`).catch(() => undefined);
  if (p === null) notFound();
  if (p === undefined) {
    return (
      <Container className="space-y-4 py-12">
        <h1 className="text-3xl font-extrabold text-site-navy">Product</h1>
        <p className="rounded-site border border-site-line bg-site-card p-6 font-semibold text-site-navy">
          This product is not available right now. Please try again in a minute.
        </p>
      </Container>
    );
  }
  const [files, siblings, layout, f] = await Promise.all([
    serverGetFresh<PublicFile[]>(`/public/products/${p.slug}/files`).catch(() => null),
    serverGetFresh<Product[]>(`/public/products?category=${encodeURIComponent(p.category_slug)}`).catch(() => null),
    siteLayout(),
    features(),
  ]);
  const photos = (files ?? []).filter((x) => x.content_type.startsWith('image/'));
  const docs = (files ?? []).filter((x) => !x.content_type.startsWith('image/'));
  const image = imageOf(p) || photos[0]?.url || null;
  const packs = hasPackData(p);
  const types = (siblings ?? []).length >= 2 ? siblings! : [];
  const pickerLists = { kinds: unique(p.pack_kinds), blends: unique(p.blends), bulk: unique(p.bulk_sizes) };
  // Which sections have something to show; the order is worked out from the names first
  // A product with pack data shows its minimum order inside the pack picker (the catalogue design's "your pack → 1
  // container"); the separate order steps stay for one with only a minimum order
  // (Website builder may list moq_flow as on for such a product: it then has nothing of its own to show)
  const steps = !packs && !!(p.moq ?? '').trim();
  const available = ['product_intro', ...(types.length ? ['type_nav'] : []), ...(packs ? ['pack_picker'] : []),
    ...(steps ? ['moq_flow'] : []), ...(f.gated_actions ? ['enquiry'] : [])];
  const names = orderBlocks(layout.product, Object.fromEntries(available.map((n) => [n, true])));
  const introFirst = names.length === 0 || names[0] === 'product_intro';
  const intro = (main: boolean) => <ProductIntro p={p} image={image} uploaded={!!image && isUploaded(image)} docs={docs} main={main} />;
  const blocks: Record<string, () => React.ReactNode> = {
    product_intro: () => intro(introFirst),
    ...(types.length ? { type_nav: () => <TypeNav current={p.slug} products={types} category={p.category_name} categorySlug={p.category_slug} /> } : {}),
    ...(packs ? { pack_picker: () => <PackPicker productSlug={p.slug} productName={p.name} kinds={pickerLists.kinds} blends={pickerLists.blends} bulkSizes={pickerLists.bulk} moq={p.moq ?? ''} quote={f.gated_actions} privateLabel={p.private_label} /> } : {}),
    ...(steps ? { moq_flow: () => <MoqFlow moq={p.moq} /> } : {}),
    // The four enquiry actions follow features.ini gated_actions, as on today's page
    ...(f.gated_actions ? { enquiry: () => <ProductEnquiry productSlug={p.slug} productName={p.name} quote={!packs} /> } : {}),
  };
  return (
    <Container className="space-y-10 py-12">
      <JsonLd data={{ '@context': 'https://schema.org', '@type': 'Product', name: p.name, description: summary(p.description), category: p.category_name, brand: { '@type': 'Organization', name: 'KJS India' } }} />
      <nav className="text-sm text-site-muted" aria-label="Breadcrumb">
        <Link href="/products" className="hover:text-site-navy">Products</Link> /{' '}
        <Link href={`/categories/${p.category_slug}`} className="hover:text-site-navy">{p.category_name}</Link> /{' '}
        <span className="text-site-navy">{p.name}</span>
      </nav>
      {/* The page's one h1 comes first: the intro's, or a hidden one when the intro isn't the first section */}
      {!introFirst && <h1 className="sr-only">{p.name}</h1>}
      <PageBlocks page="product" layout={layout} blocks={blocks} fallback={intro(true)} />
      {/* The product's name and photo are the page: shown even when the saved list leaves the intro out */}
      {names.length > 0 && !names.includes('product_intro') && intro(false)}
    </Container>
  );
}

export default async function ProductPage({ params }: Props) {
  const { slug } = await params;
  return <NewProduct slug={slug} />;
}
