import type { Metadata } from 'next';
import { CategoryGrid } from '@/features/catalogue';
import EnquiryButton from '@/components/public/EnquiryButton';
import { ProductCard } from '@/features/catalogue';
import Reveal from '@/shared/ui/Reveal';
import { serverGet, texts } from '@/shared/lib/api';
import { type Category, type Product } from '@/features/catalogue';
import { imageOf } from '@/features/catalogue';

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

export default async function ProductsPage() {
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
