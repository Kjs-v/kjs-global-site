// P3: Product page. Prices are not shown until KJS approves them (backlog I3 / D19).
import type { Metadata } from 'next';
import Image from 'next/image';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { JsonLd } from '@/shells/site/JsonLd';
import { GatedActions } from '@/features/enquiry';
import { OfferBadge, type Product, type PublicFile, imageOf, isUploaded, itemsOf, summary } from '@/features/catalogue';
import { TrackView } from '@/features/site-insights';
import { features, serverGetFresh, siteUi } from '@/shared/lib/api';
import { ProductIntro, TypeNav } from '@/features/catalogue';
import { ProductEnquiry } from '@/features/enquiry';
import { MoqFlow, PackPicker, hasPackData } from '@/features/packs';
import { PageBlocks, orderBlocks, siteLayout } from '@/features/website-builder';
import Container from '@/shared/ui/site/Container';
import { SITE } from '@/shared/lib/site';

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

/** The new look (site_ui.ini new_look, D7): the "product" sections in the Website builder's order. The pack picker
 *  and the order steps show only for a product with pack data (Admin > Products pack lists) or a minimum order; a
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
  const available = ['product_intro', ...(types.length ? ['type_nav'] : []), ...(packs ? ['pack_picker'] : []),
    ...(packs || p.moq.trim() ? ['moq_flow'] : []), ...(f.gated_actions ? ['enquiry'] : [])];
  const names = orderBlocks(layout.product, Object.fromEntries(available.map((n) => [n, true])));
  const introFirst = names.length === 0 || names[0] === 'product_intro';
  const intro = (main: boolean) => <ProductIntro p={p} image={image} uploaded={!!image && isUploaded(image)} docs={docs} main={main} />;
  const blocks: Record<string, () => React.ReactNode> = {
    product_intro: () => intro(introFirst),
    ...(types.length ? { type_nav: () => <TypeNav current={p.slug} products={types} category={p.category_name} categorySlug={p.category_slug} /> } : {}),
    ...(packs ? { pack_picker: () => <PackPicker productSlug={p.slug} productName={p.name} kinds={pickerLists.kinds} blends={pickerLists.blends} bulkSizes={pickerLists.bulk} quote={f.gated_actions} /> } : {}),
    ...(packs || p.moq.trim() ? { moq_flow: () => <MoqFlow moq={p.moq} /> } : {}),
    // The four enquiry actions follow features.ini gated_actions, as on today's page
    ...(f.gated_actions ? { enquiry: () => <ProductEnquiry productSlug={p.slug} productName={p.name} quote={!packs} /> } : {}),
  };
  return (
    <Container className="space-y-10 py-12">
      <TrackView slug={p.slug} />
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
  if ((await siteUi()).new_look) return <NewProduct slug={slug} />;
  const p = await serverGetFresh<Product>(`/public/products/${encodeURIComponent(slug)}`);
  if (!p) notFound();
  const [files, f] = await Promise.all([serverGetFresh<PublicFile[]>(`/public/products/${p.slug}/files`).catch(() => null), features()]);
  const photos = (files ?? []).filter((x) => x.content_type.startsWith('image/'));
  const docs = (files ?? []).filter((x) => !x.content_type.startsWith('image/'));
  const ownImage = imageOf(p);
  const mainImage = ownImage || photos[0]?.url;

  const facts = [
    ['Category', p.category_name],
    ['Pack formats', p.pack_formats || 'On request'],
    ['Minimum order', p.moq || 'On request'],
    ['Private label', p.private_label ? 'Available' : 'No'],
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-12">
      <TrackView slug={p.slug} />
      <JsonLd
        data={{
          '@context': 'https://schema.org',
          '@type': 'Product',
          name: p.name,
          description: summary(p.description),
          category: p.category_name,
          brand: { '@type': 'Organization', name: 'KJS India' },
        }}
      />
      <nav className="text-sm text-slate-500">
        <Link href="/products" className="hover:text-slate-900">Products</Link> /{' '}
        <Link href={`/categories/${p.category_slug}`} className="hover:text-slate-900">{p.category_name}</Link> /{' '}
        <span className="text-slate-900">{p.name}</span>
      </nav>
      <div className="grid gap-8 md:grid-cols-2">
        <div className="card relative flex aspect-square items-center justify-center overflow-hidden bg-paper">
          {mainImage ? (
            <Image src={mainImage} alt={p.name} fill className="object-contain" sizes="(max-width: 768px) 100vw, 50vw" unoptimized={isUploaded(mainImage)} />
          ) : (
            <span className="text-slate-400">{p.category_name}</span>
          )}
        </div>
        <div className="space-y-5">
          <div className="flex flex-wrap gap-2">
            <span className="rounded bg-gold/15 px-2 py-0.5 text-xs font-semibold text-gold-dark">{p.category_name}</span>
            {p.private_label && <span className="rounded bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700">Available with your brand</span>}
            <OfferBadge percent={p.offer_percent} />
          </div>
          <h1 className="text-3xl font-bold">{p.name}</h1>
          <p className="text-sm text-slate-500">Made in Hyderabad, India</p>
          {p.description && <p className="whitespace-pre-line text-slate-700">{p.description}</p>}
          {itemsOf(p).length > 0 && (
            // The catalogue items (R19): their own list now, no longer lines inside the description
            <div>
              <p className="mb-2 text-sm font-semibold">Items in our catalogue</p>
              <ul className="space-y-1 text-sm text-slate-700">
                {itemsOf(p).map((i, n) => (
                  <li key={`${i.no}-${n}`}>
                    <span className="font-medium">Item {i.no}</span>{i.variant && ` (${i.variant})`}: {i.weight}, {i.pieces} pieces per box, {i.perCase} per case
                  </li>
                ))}
              </ul>
            </div>
          )}
          <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-slate-200">
            {facts.map(([k, v]) => (
              <div key={k} className="bg-white p-3">
                <dt className="text-xs font-semibold uppercase text-slate-500">{k}</dt>
                <dd className="text-sm font-medium">{v}</dd>
              </div>
            ))}
          </dl>
          {f.gated_actions && <GatedActions productSlug={p.slug} productName={p.name} />}
          {docs.length > 0 && (
            <ul className="text-sm">
              {docs.map((d) => <li key={d.id}><a href={d.url} className="underline">{d.name}</a></li>)}
            </ul>
          )}
          <div className="flex flex-wrap gap-3">
            <a href={`${SITE.whatsapp}?text=${encodeURIComponent(`Hi, I'm interested in ${p.name}.`)}`} target="_blank" rel="noopener" className="btn-ghost">
              WhatsApp sales
            </a>
          </div>
          <p className="text-xs text-slate-500">No online payment. Our sales team replies with a quote.</p>
        </div>
      </div>
    </div>
  );
}
