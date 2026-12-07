// The new website look: the top of a product page (product_intro): photo, name, badges, description, catalogue items,
// the facts, downloads and WhatsApp. `main`: the page's h1 (the first section); false = an h2 (a hidden h1 is above).
// As in the catalogue design (7 Dec 2026): a wide photo beside the name and text, then the facts: blends, bulk sizes and
// minimum order from Admin > Products (each only when set; the older free-text pack formats when no pack kinds are set),
// and "Private label: Available" when the product is offered with the buyer's brand.
import Image from 'next/image';
import { SITE } from '@/shared/lib/site';
import type { Product, PublicFile } from './api';
import { itemsOf, listText } from './catalogue';
import OfferBadge from './OfferBadge';

type Props = { p: Product; image: string | null; uploaded: boolean; docs: PublicFile[]; main?: boolean };

export default function ProductIntro({ p, image, uploaded, docs, main = true }: Props) {
  const Heading = main ? 'h1' : 'h2';
  const items = itemsOf(p);
  const facts = ([
    ['Blends', listText(p.blends)],
    ['Bulk', listText(p.bulk_sizes)],
    // ?? '': an older API (or a hand-edited row) may send null; never a crash for it
    ['Packs', p.pack_kinds?.length ? '' : (p.pack_formats ?? '').trim()],
    ['Minimum order', (p.moq ?? '').trim() || 'On request'],
    ['Private label', p.private_label ? 'Available with your brand' : ''],
  ] as const).filter(([, v]) => v);
  return (
    <section aria-labelledby="product-title" className="grid items-center gap-9 md:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
      <div className="relative flex aspect-[16/10] items-center justify-center overflow-hidden rounded-[20px] border border-site-line bg-site-cream">
        {image
          ? <Image src={image} alt={p.name} fill className="object-cover" sizes="(max-width: 768px) 100vw, 45vw" unoptimized={uploaded} />
          : <span className="text-site-muted">{p.category_name}</span>}
        <OfferBadge percent={p.offer_percent} className="absolute left-3 top-3" />
      </div>
      <div className="min-w-0 space-y-4">
        <Heading id="product-title" className="text-[clamp(32px,3.8vw,54px)] font-extrabold leading-tight text-site-navy">{p.name}</Heading>
        {p.description && <p className="max-w-[56ch] whitespace-pre-line text-site-muted">{p.description}</p>}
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
        <dl className="m-0 grid gap-2">
          {facts.map(([k, v]) => (
            <div key={k} className="flex flex-wrap gap-x-3.5 gap-y-1">
              <dt className="min-w-[110px] font-bold text-site-navy">{k}</dt>
              <dd className="m-0 text-site-muted">{v}</dd>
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
