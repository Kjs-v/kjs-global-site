// Private label: how it works and the configurator (pick product, pack, quantity,
// market -> send to sales). No price is shown until KJS gives price bands (backlog I3, A23).
import type { Metadata } from 'next';
import Configurator from '@/components/public/Configurator';
import EnquiryButton from '@/components/public/EnquiryButton';
import { features, serverGet } from '@/shared/lib/api';
import { type Product } from '@/features/catalogue';

export const metadata: Metadata = {
  title: 'Private label',
  description: 'Your brand, our factory: private-label coffee, health drinks and confectionery in stick packs, sachets and pouches.',
};

const STEPS = [
  { t: 'Tell us your product', d: 'Recipe, pack format, quantity and target market.' },
  { t: 'Samples and recipe', d: 'Our R&D team prepares samples and adjusts the recipe with you.' },
  { t: 'Packaging and approvals', d: 'Your artwork on our packs; documents for your market.' },
  { t: 'Production and dispatch', d: 'Made, packed and shipped from Hyderabad.' },
];

export default async function PrivateLabelPage() {
  // features.ini configurator = false: no configurator (the API would refuse its send, TC-PUB-22); a plain
  // enquiry button instead, so the page still has a way to tell us about the product
  const f = await features();
  const products = f.configurator ? ((await serverGet<Product[]>('/public/products')) ?? []) : [];
  return (
    <div className="mx-auto max-w-7xl space-y-12 px-4 py-12">
      <div className="max-w-3xl space-y-3">
        <p className="eyebrow">Private label</p>
        <h1 className="text-4xl font-bold">Your brand, our factory</h1>
        <p className="text-lg text-slate-600">Coffee, health drinks and confectionery, blended and packed under your label.</p>
      </div>

      <ol className="grid gap-4 md:grid-cols-4">
        {STEPS.map((s, i) => (
          <li key={s.t} className="card p-5">
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gold font-bold text-ink">{i + 1}</span>
            <p className="mt-3 font-semibold">{s.t}</p>
            <p className="text-sm text-slate-600">{s.d}</p>
          </li>
        ))}
      </ol>

      <section>
        <div className="card p-6">
          {f.configurator ? (
            <Configurator products={products.filter((p) => p.private_label).map((p) => ({ slug: p.slug, name: p.name, formats: p.pack_formats, category: p.category_name }))} />
          ) : (
            <div className="flex flex-col items-start gap-3 md:flex-row md:items-center md:justify-between">
              <p className="text-slate-700">Tell us your product, pack format, quantity and market, and our sales team will come back to you.</p>
              <EnquiryButton label="Start your private label" source="enquiry_form" title="Private label enquiry" className="btn-gold" />
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
