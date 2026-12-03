// The new website look: the top of a product page (product_intro): photo, name, badges, description, catalogue items,
// the facts, downloads and WhatsApp. `main`: the page's h1 (the first section); false = an h2 (a hidden h1 is above).
import Image from 'next/image';
import { SITE } from '@/shared/lib/site';
import type { Product, PublicFile } from './api';
import { itemsOf } from './catalogue';
import OfferBadge from './OfferBadge';

type Props = { p: Product; image: string | null; uploaded: boolean; docs: PublicFile[]; main?: boolean };

export default function ProductIntro({ p, image, uploaded, docs, main = true }: Props) {
  const Heading = main ? 'h1' : 'h2';
  const items = itemsOf(p);
  const facts = [
    ['Pack formats', p.pack_formats || 'On request'],
    ['Minimum order', p.moq || 'On request'],
    ['Private label', p.private_label ? 'Available' : 'No'],
  ];
  return (
    <section aria-labelledby="product-title" className="grid gap-8 md:grid-cols-2">
      <div className="relative flex aspect-square items-center justify-center overflow-hidden rounded-site border border-site-line bg-site-cream">
        {image
          ? <Image src={image} alt={p.name} fill className="object-contain p-6" sizes="(max-width: 768px) 100vw, 50vw" unoptimized={uploaded} />
          : <span className="text-site-muted">{p.category_name}</span>}
      </div>
      <div className="space-y-5">
        <div className="flex flex-wrap gap-2">
          <span className="rounded-full border border-site-line bg-site-card px-3 py-1 text-xs font-bold text-site-navy">{p.category_name}</span>
          {p.private_label && <span className="rounded-full bg-site-accent/15 px-3 py-1 text-xs font-bold text-site-rust">Available with your brand</span>}
          <OfferBadge percent={p.offer_percent} />
        </div>
        <Heading id="product-title" className="text-3xl font-extrabold text-site-navy md:text-4xl">{p.name}</Heading>
        <p className="text-sm text-site-muted">Made in Hyderabad, India</p>
        {p.description && <p className="whitespace-pre-line text-site-ink">{p.description}</p>}
        {items.length > 0 && (
          <div>
            <p className="mb-2 text-sm font-bold text-site-navy">Items in our catalogue</p>
            <ul className="space-y-1 text-sm text-site-ink">
              {items.map((i, n) => (
                <li key={`${i.no}-${n}`}>
                  <span className="font-semibold">Item {i.no}</span>{i.variant && ` (${i.variant})`}: {i.weight}, {i.pieces} pieces per box, {i.perCase} per case
                </li>
              ))}
            </ul>
          </div>
        )}
        <dl className="grid grid-cols-1 gap-px overflow-hidden rounded-site border border-site-line bg-site-line sm:grid-cols-3">
          {facts.map(([k, v]) => (
            <div key={k} className="bg-site-card p-3">
              <dt className="text-xs font-bold uppercase text-site-muted">{k}</dt>
              <dd className="text-sm font-semibold text-site-navy">{v}</dd>
            </div>
          ))}
        </dl>
        {docs.length > 0 && (
          <ul className="space-y-1 text-sm">
            {docs.map((d) => <li key={d.id}><a href={d.url} className="text-site-rust underline">{d.name}</a></li>)}
          </ul>
        )}
        <a href={`${SITE.whatsapp}?text=${encodeURIComponent(`Hi, I'm interested in ${p.name}.`)}`} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 items-center rounded-full border border-site-line bg-site-card px-5 text-sm font-bold text-site-navy hover:border-site-gold">
          WhatsApp sales
        </a>
      </div>
    </section>
  );
}
