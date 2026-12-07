// The new website look's product card: photo, name, category, pack formats, and its pack kinds as small labels when
// set (Admin > Products, e.g. Stick pack, Jar); the whole card opens the product page.
import Image from 'next/image';
import Link from 'next/link';
import type { Product } from './api';
import { imageOf, isUploaded } from './catalogue';
import OfferBadge from './OfferBadge';

export default function SiteProductCard({ p }: { p: Product }) {
  const img = imageOf(p);
  return (
    <Link href={`/products/${p.slug}`} className="group flex w-full flex-col overflow-hidden rounded-site border border-site-line bg-site-card no-underline shadow-site transition hover:border-site-gold">
      <div className="relative flex aspect-[4/3] items-center justify-center bg-site-cream">
        {/* "Up to X% OFF" when staff set an offer (Admin > Products), as on today's product cards */}
        <OfferBadge percent={p.offer_percent} className="absolute left-2 top-2" />
        {img
          ? <Image src={img} unoptimized={isUploaded(img)} alt="" width={320} height={240} className="h-full w-full object-contain p-3 transition-transform duration-500 group-hover:scale-[1.03]" />
          : <span className="px-3 text-center text-sm font-semibold text-site-muted">{p.name}</span>}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-4">
        <p className="text-xs font-bold uppercase tracking-wide text-site-muted">{p.category_name}</p>
        <h3 className="font-bold text-site-navy">{p.name}</h3>
        {p.pack_formats && <p className="text-sm text-site-ink">{p.pack_formats}</p>}
        {!!p.pack_kinds?.length && (
          <ul className="mt-2 flex list-none flex-wrap gap-1.5 p-0" aria-label="Pack types">
            {p.pack_kinds.map((k) => <li key={k} className="rounded-full border border-site-line px-2.5 py-0.5 text-[13px] font-semibold text-site-ink">{k}</li>)}
          </ul>
        )}
      </div>
    </Link>
  );
}
