// The new home page's first section (home_hero): the headline, the client logos, the two buttons, the pack carousel.
import { EnquiryButton } from '@/features/enquiry';
import type { PublicPack } from '@/features/website-builder';
import Container from '@/shared/ui/site/Container';
import Eyebrow from '@/shared/ui/site/Eyebrow';
import { buttonClass } from '@/shared/ui/site/Button';
import Link from 'next/link';
import PackCarousel from './PackCarousel';
import type { Logo } from './showcase';

/** main: the page's h1 (the first section); false = an h2 (the page has its h1 above) */
type Props = { title: string; text: string; logos: Logo[]; packs: PublicPack[]; carouselSeconds: number; main?: boolean };

export default function HomeHero({ title, text, logos, packs, carouselSeconds, main = true }: Props) {
  const Heading = main ? 'h1' : 'h2';
  return (
    <section className="bg-site-cream py-12 md:py-16" aria-labelledby="home-title">
      <Container>
        <Eyebrow>Co-manufacturing · Hyderabad, India</Eyebrow>
        <Heading id="home-title" className="mt-3 max-w-3xl text-4xl font-extrabold text-site-navy md:text-5xl">{title}</Heading>
        {text && <p className="mt-4 max-w-2xl text-lg text-site-ink">{text}</p>}
        {logos.length > 0 && (
          <div className="mt-6 flex flex-wrap items-center gap-3" role="group" aria-label="Clients we make for">
            <span className="text-xs font-bold uppercase tracking-wide text-site-muted">Trusted by</span>
            {logos.map((l) => l.logo ? (
              // eslint-disable-next-line @next/next/no-img-element -- an uploaded logo (Admin > Website > Partner logos)
              <img key={l.name} src={l.logo} alt={l.name} className="h-8 w-auto max-w-[120px] object-contain" />
            ) : (
              <span key={l.name} className="rounded-full border border-site-line bg-site-card px-3 py-1 text-sm font-semibold text-site-navy">{l.name}</span>
            ))}
          </div>
        )}
        <div className="mt-8 flex flex-wrap gap-3">
          <Link href="/products" className={buttonClass('accent', 'lg')}>Explore Products</Link>
          <EnquiryButton label="Get a quote" source="quote" title="Get a quote" className={buttonClass('ghost', 'lg')} />
        </div>
        {packs.length > 0 && <div className="mt-10"><PackCarousel packs={packs} seconds={carouselSeconds} /></div>}
      </Container>
    </section>
  );
}
