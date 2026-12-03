// The home page (the new look, D5): the "home" sections in the Website builder's order (hero with client logos and
// the pack carousel, the numbers, the offer line). Server-rendered so Google sees everything; data from the API.
import type { Metadata } from 'next';
import { OfferLine } from '@/features/enquiry';
import { HomeHero, Stats, cleanStats, heroLogos } from '@/features/showcase';
import { PageBlocks, clientPacks, orderBlocks, siteLayout } from '@/features/website-builder';
import { publicHero } from '@/features/website-content';
import { brandPartners } from '@/features/partners';
import { siteUi, SITE_UI_FALLBACK, texts } from '@/shared/lib/api';
import { SITE } from '@/shared/lib/site';

// Title and description are editable in Admin > Website > Text & SEO (defaults in content_service.py)
export async function generateMetadata(): Promise<Metadata> {
  const t = await texts();
  return { title: { absolute: t['seo.home.title'] ?? 'KJS India' }, description: t['seo.home.description'] };
}

async function NewHome({ carouselSeconds }: { carouselSeconds: number }) {
  const [t, hero, brands, packs, layout] = await Promise.all([texts(), publicHero(), brandPartners(), clientPacks(), siteLayout()]);
  const heroBlock = (main = true) => (
    <HomeHero
      main={main}
      title={t['home.hero_title'] || SITE.tagline}
      text={t['home.hero_text'] || 'Made and packed for your brand in Hyderabad, India.'}
      logos={heroLogos(brands, SITE.trustedBy)}
      packs={packs}
      carouselSeconds={carouselSeconds}
    />
  );
  // A section with nothing to show is left out of the list, so "only the numbers on, but none saved" falls back to the
  // hero instead of a blank page
  const stats = cleanStats(hero.stats);
  // In the default order (DEFAULT_LAYOUT.home): used as it is when no list is saved. The order is worked out from the
  // names first (orderBlocks only reads the keys), then the blocks are made.
  const available = ['home_hero', ...(stats.length ? ['stats'] : []), 'offer_line'];
  const names = orderBlocks(layout.home, Object.fromEntries(available.map((n) => [n, true])));
  // The page's one h1 comes first: the hero's when the hero is the first section; otherwise a hidden one before
  // everything (the hero's title is then an h2), so headings stay in order for screen readers and Google
  const heroFirst = names.length === 0 || names[0] === 'home_hero';
  const blocks: Record<string, () => React.ReactNode> = {
    home_hero: () => heroBlock(heroFirst), ...(stats.length ? { stats: () => <Stats stats={stats} /> } : {}),
    offer_line: () => <OfferLine />,
  };
  return (
    <>
      {!heroFirst && <h1 className="sr-only">KJS India: {t['home.hero_title'] || SITE.tagline}</h1>}
      <PageBlocks page="home" layout={layout} blocks={blocks} fallback={heroBlock()} />
    </>
  );
}

export default async function HomePage() {
  const ui = await siteUi();
  return <NewHome carouselSeconds={ui.pack_carousel_seconds ?? SITE_UI_FALLBACK.pack_carousel_seconds ?? 30} />;
}
