// The new website look: the client packs as a still grid (client_packs): "Packs we make" on a category page, "<Category>
// we pack" on the products page (the catalogue design's "Coffee we pack"). Each card: photo, name, client.
import type { PublicPack } from '@/features/website-builder';

type Props = { packs: PublicPack[]; title?: string; id?: string };

export default function ClientPacksGrid({ packs, title = 'Packs we make', id = 'packs-title' }: Props) {
  if (packs.length === 0) return null;
  return (
    <section aria-labelledby={id} className="space-y-4">
      <h2 id={id} className="text-2xl font-bold text-site-navy">{title}</h2>
      <ul className="grid list-none grid-cols-2 gap-3 p-0 sm:grid-cols-3 sm:gap-4 lg:grid-cols-5">
        {packs.map((p, i) => (
          <li key={i} className="flex flex-col overflow-hidden rounded-site border border-site-line bg-site-card transition hover:-translate-y-1 hover:border-site-gold">
            {/* white behind the photo also in dark mode: pack photos are made for white */}
            {/* eslint-disable-next-line @next/next/no-img-element -- an uploaded photo, already made smaller on upload */}
            <img src={p.photo} alt={`${p.name}${p.client ? `, made for ${p.client}` : ''}`} loading="lazy" className="aspect-[4/5] w-full bg-[#fff] object-contain p-3" />
            <span className="px-3 pt-3 text-[15px] font-bold leading-snug text-site-navy sm:px-4 sm:text-base">{p.name}</span>
            <span className="px-3 pb-3 text-sm text-site-muted sm:px-4 sm:pb-4">{p.client || ' '}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
