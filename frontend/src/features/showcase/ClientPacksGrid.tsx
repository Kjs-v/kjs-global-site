// The new website look: "Packs we make" (client_packs on a category page): the client packs as a still grid.
import type { PublicPack } from '@/features/website-builder';

export default function ClientPacksGrid({ packs }: { packs: PublicPack[] }) {
  if (packs.length === 0) return null;
  return (
    <section aria-labelledby="packs-title" className="space-y-4">
      <h2 id="packs-title" className="text-2xl font-bold text-site-navy">Packs we make</h2>
      <ul className="grid list-none grid-cols-2 gap-4 p-0 sm:grid-cols-3 lg:grid-cols-6">
        {packs.map((p, i) => (
          <li key={i} className="flex flex-col items-center gap-2 rounded-site border border-site-line bg-site-card p-3">
            {/* eslint-disable-next-line @next/next/no-img-element -- an uploaded photo, already made smaller on upload */}
            <img src={p.photo} alt={`${p.name}${p.client ? `, made for ${p.client}` : ''}`} loading="lazy" className="h-32 w-full object-contain" />
            <span className="text-center text-xs text-site-muted">{p.name}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
