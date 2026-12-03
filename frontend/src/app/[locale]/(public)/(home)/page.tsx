// P1: Home, laid out like a B2B marketplace: search, category menu, banner, product range with
// quick view and an enquiry list. Server-rendered so Google sees everything. All data comes from the API.
import Image from 'next/image';
import Link from 'next/link';
import { EnquiryButton, OfferLine } from '@/features/enquiry';
import { HomeHero, Stats, cleanStats, heroLogos } from '@/features/showcase';
import { PageBlocks, clientPacks, orderBlocks, siteLayout } from '@/features/website-builder';
import { CatalogueProvider, CategoryMenu, HomeProductCard, HomeSearch, ProductExplorer, RecommendedProducts, type Category, type Product, coffeeOnly, focusText, isUploaded, toHomeProduct, type HomeProduct } from '@/features/catalogue';
import { HeroCarousel, type Slide, StepsLightUp, CountUp, publicHero, type HeroTone } from '@/features/website-content';
import { PartnerStrip, type StripPartner, brandPartners } from '@/features/partners';
import Reveal from '@/shared/ui/Reveal';
import type { Metadata } from 'next';
import { serverGet, siteUi, SITE_UI_FALLBACK, texts } from '@/shared/lib/api';
import { SITE } from '@/shared/lib/site';

// Title, description and headline are editable in Admin > Website (defaults in content_service.py).
export async function generateMetadata(): Promise<Metadata> {
  // Categories down: the normal title and description, never an error page
  const [t, categories, ui] = await Promise.all([texts(), serverGet<Category[]>('/public/categories').catch(() => null), siteUi()]);
  // The new look has no coffee special cases (6.1): its title and description are the general ones
  const coffee = !ui.new_look && coffeeOnly(categories);
  return {
    title: { absolute: focusText(t, 'seo.home.title', coffee) ?? 'KJS India' },
    description: focusText(t, 'seo.home.description', coffee),
  };
}

// "Popular" shows the products marked best seller in Admin > Products; these until any are marked
const POPULAR_FALLBACK = ['gofrey-crispy-x2', 'pacho-mellow', 'petit-beurre-biscuits', 'maxi-cream-wafers', 'wafer-time'];
// While Coffee is the only category shown (Admin > Products > Categories): the coffee products
const COFFEE = ['agglomerated-instant-coffee', 'spray-dried-instant-coffee', 'freeze-dried-instant-coffee', 'coffee-3-in-1-premix'];

// Background colours an admin slide can pick (hero_service.TONES): the soft gradients of the built-in slides
const HERO_TONES: Record<HeroTone, string> = {
  gold: 'from-[#FDF0D9] via-[#F8DDAE] to-[#F1C47C]',
  rose: 'from-[#FBEDEA] via-[#F4D3CD] to-[#E9B4AB]',
  cream: 'from-[#FFF8E1] via-[#FBE7A8] to-[#F2CF6B]',
};

/** "A, B and C" */
const listWithAnd = (xs: string[]) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);

const STEPS = [
  { title: 'Send your requirement', text: 'Product, pack size, volume and destination. One form, or the enquiry list.' },
  { title: 'Get quote and samples', text: 'Our sales team replies within one working day with prices and samples.' },
  { title: 'Approve your pack', text: 'Our recipe in your brand and design, or our own KJS India brands.' },
  { title: 'Production and dispatch', text: 'Made in our Hyderabad factory under ISO and FSSC 22000 quality systems.' },
];

/** The new look (site_ui.ini new_look, D5): the sections the Website builder lists for "home", in its order.
 *  Each section shows only what it has (no client packs: no carousel; no numbers: no numbers section). */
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
  if (ui.new_look) return <NewHome carouselSeconds={ui.pack_carousel_seconds ?? SITE_UI_FALLBACK.pack_carousel_seconds ?? 30} />;
  const [categories, productList, t, hero, brands] = await Promise.all([
    serverGet<Category[]>('/public/categories'),
    serverGet<Product[]>('/public/products'),
    texts(),
    publicHero(), // Admin > Website > Hero; empty = the built-in slides and live counts below
    brandPartners(), // Admin > Website > Partner logos; empty = the built-in names
  ]);
  // Look and motion switches (config/site_ui.ini). enabled = false: the home page as it was before.
  const on = ui.enabled;
  // The brands we make for: with logos from Admin, else the built-in names (also used in the banner text)
  const partners: StripPartner[] = brands.length ? brands : SITE.trustedBy.map((name) => ({ name, logo: null }));
  const partnerNames = partners.map((p) => p.name);
  const revealFrom = on && ui.reveal_left_to_right ? 'left' : 'auto';
  const cats = categories ?? []; // the API leaves out hidden categories (Admin > Products > Categories)
  // Coffee-only: Coffee is the only category shown. The texts, pictures and lists below follow it.
  const coffee = coffeeOnly(categories);
  const all = productList ?? [];
  // One small list for the browser (shared by search, menu and product range)
  const products = all.map(toHomeProduct);
  const itemCount = products.reduce((n, p) => n + p.items.length, 0);

  // Pictures for the banner: chosen products if they exist, else any products with a picture
  const withImage = products.filter((p) => p.image);
  const pick = (slugs: string[]) => {
    const chosen = slugs.map((s) => withImage.find((p) => p.slug === s)).filter((p): p is HomeProduct => !!p);
    return (chosen.length ? chosen : withImage.slice(0, 3)).map((p) => p.image!);
  };
  const builtInSlides: Slide[] = [
    {
      // The headline and text editable in Admin > Website
      eyebrow: 'Co-manufacturing · Hyderabad, India',
      title: t['home.hero_title'] ?? SITE.tagline,
      // The backend sends one, but /public/texts can fail (texts() is then {}) or an admin can save it empty:
      // never a headline with no text (CR29)
      text: focusText(t, 'home.hero_text', coffee) || 'Made and packed for your brand in Hyderabad, India. Trusted by global leaders like Nestlé, Unilever, Mayora.',
      href: '#range',
      cta: 'Explore the range',
      images: pick(coffee ? COFFEE.slice(0, 3) : ['gofrey-crispy-x2', 'pacho-chocolate-bar', 'bigy-mellow']),
      tone: 'from-[#FDF0D9] via-[#F8DDAE] to-[#F1C47C]',
    },
    coffee
      ? {
          eyebrow: 'Coffee catalogue',
          title: 'Instant coffee for your brand',
          text: 'Agglomerated, spray-dried and freeze-dried coffee in 10% to 100% blends: stick packs, jars, tins, pouches, or bulk in 20, 50 and 250 kg.',
          href: '#range',
          cta: 'See the coffee range',
          images: pick([COFFEE[3], COFFEE[0], COFFEE[2]]),
          tone: 'from-[#FBEDEA] via-[#F4D3CD] to-[#E9B4AB]',
        }
      : {
          eyebrow: 'Confectionery catalogue',
          title: 'Chocolate bars, wafers and biscuits for your brand',
          text: products.length
            ? `${products.length} product families and ${itemCount} items, made and packed in Hyderabad for retailers, distributors and importers.`
            : 'Made and packed in Hyderabad for retailers, distributors and importers.',
          href: '#range',
          cta: 'See all products',
          images: pick(['pitaro-sandwich-biscuits', 'wafer-time', 'extreme4-dark']),
          tone: 'from-[#FBEDEA] via-[#F4D3CD] to-[#E9B4AB]',
        },
    {
      eyebrow: 'Private label',
      title: 'Your brand on our proven recipes',
      text: `Pick a product, choose the pack and weight, and launch faster with the co-manufacturer trusted by ${listWithAnd(partnerNames)}.`,
      href: '/private-label',
      cta: 'Build your private label',
      images: pick(coffee ? [COFFEE[1], COFFEE[2], COFFEE[3]] : ['maxi-big-wafers-chocolate', 'lupita-duble', 'peti-latte-2in1']),
      // Yellow instead of green with the refresh on (site_ui.ini)
      tone: on ? 'from-[#FFF8E1] via-[#FBE7A8] to-[#F2CF6B]' : 'from-[#EEF5EF] via-[#D9EADC] to-[#B7D5BE]',
    },
  ];
  // The admin's slides (Admin > Website > Hero) replace the built-in ones when any are switched on.
  // An empty button text or link falls back to "Explore the range" (#range).
  const slides: Slide[] = hero.slides.length
    ? hero.slides.map((s) => ({
        eyebrow: s.eyebrow, title: s.title, text: s.text,
        href: s.cta_link || '#range', cta: s.cta_text || 'Explore the range',
        images: s.images, tone: HERO_TONES[s.tone] ?? HERO_TONES.gold,
      }))
    : builtInSlides;

  const bestSellers = all.filter((p) => p.is_best_seller).map((p) => p.slug);
  // "Best sellers" section: every product really ticked in Admin > Products (no fallback list, no cut-off;
  // `products` is `all` mapped, so the same index is the same product)
  const bestSellerCards = products.filter((_, i) => all[i].is_best_seller);
  const popular = (bestSellers.length ? bestSellers : coffee ? COFFEE : POPULAR_FALLBACK)
    .map((s) => products.find((p) => p.slug === s))
    .filter((p): p is HomeProduct => !!p)
    .slice(0, 6);
  const stocked = cats.filter((c) => c.product_count > 0);
  const onRequest = cats.filter((c) => c.product_count === 0);
  // Dark stats box: the admin's numbers (Admin > Website > Hero), else real facts from the catalogue, which
  // need the product list (no made-up count if the API is down)
  const stats: [string, string][] = hero.stats.length
    ? hero.stats.map((s) => [s.number, s.label])
    : products.length > 0
      ? [
          [String(products.length), 'product families in the catalogue'],
          [String(itemCount), 'items and pack sizes to choose from'],
          ['0.9–3 g', 'precise stick-pack fills'],
        ]
      : [];

  return (
    <CatalogueProvider products={products}>
      {/* Always present (the slides change and hidden ones are inert): for screen readers and Google */}
      <h1 className="sr-only">KJS India: {t['home.hero_title'] ?? SITE.tagline}</h1>

      {/* Search band */}
      <section className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-5">
          <div className="grid items-center gap-3 md:grid-cols-[1fr_auto]">
            <HomeSearch categories={cats} coffee={coffee} typing={on && ui.talk === true && ui.typing_search === true} />
            <span data-say="quote" className="contents"><EnquiryButton label="Request for quotation" source="quote" title="Request for quotation" className="btn-dark rounded-full !py-3" /></span>
          </div>
          {popular.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
              <span className="text-slate-500">Popular:</span>
              {popular.map((p) => (
                <Link key={p.slug} href={`/products/${p.slug}`} className="rounded-full border border-gold/30 bg-paper px-3 py-1 text-slate-700 transition-colors hover:border-gold hover:bg-gold-light/50">
                  {p.name}
                </Link>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Category menu · banner · buyer panel */}
      {/* A soft gold glow from the top makes this row the focus of the first screen */}
      <section className="bg-paper bg-[radial-gradient(ellipse_80%_70%_at_50%_0%,rgba(217,169,48,0.16),transparent)]">
        <div className="mx-auto grid max-w-7xl gap-4 px-4 py-6 lg:min-h-[480px] lg:grid-cols-[230px_1fr_250px]">
          <CategoryMenu categories={cats} />
          <HeroCarousel slides={slides} slideSeconds={ui.slide_seconds} line={on} />
          <aside className="hidden flex-col gap-4 lg:flex">
            {/* Without the stats box this card fills the column, so no empty gap under it */}
            <div className={`card border-t-4 border-t-gold p-5 ring-1 ring-gold/20 ${stats.length > 0 ? '' : 'flex flex-1 flex-col justify-center'}`}>
              <p className="font-semibold">Buying for your brand or store?</p>
              <p className="mt-1 text-xs text-slate-600">Prices, samples and pack options from our sales team.</p>
              <span data-say="quote" className="contents"><EnquiryButton label="Request a quote" source="quote" title="Request a quote" className="btn-gold mt-4 w-full" /></span>
              <span data-say="sample" className="contents"><EnquiryButton label="Request a sample" source="sample" title="Request a sample" className="btn-ghost mt-2 w-full" /></span>
            </div>
            {stats.length > 0 && (
              <div className="card flex flex-1 flex-col justify-center divide-y divide-white/10 border-gold/40 bg-ink p-5 text-white ring-1 ring-gold/30 [&>div:not(:first-child)]:pt-3">
                {stats.map(([big, small], i) => (
                  <div key={i}>{/* by position: two admin numbers may share a label */}
                    {/* Whole numbers count up from 0 with the refresh on (site_ui.ini) */}
                    {on ? <CountUp value={big} className="text-2xl font-extrabold text-gold" /> : <p className="text-2xl font-extrabold text-gold">{big}</p>}
                    <p className="text-xs text-slate-300">{small}</p>
                  </div>
                ))}
              </div>
            )}
          </aside>
        </div>
      </section>

      {/* Trust strip: sliding (site_ui.ini partner_strip) or the still row */}
      <section className="border-y border-slate-200 bg-white">
        {on && ui.partner_strip ? (
          <PartnerStrip certs={SITE.certifications} partners={partners} pxPerSecond={ui.partner_strip_px_per_second} />
        ) : (
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-center gap-x-10 gap-y-4 px-4 py-5">
          {/* flex-wrap: on phones the logos go onto two lines instead of making the page scroll sideways */}
          <div className="flex flex-wrap items-center justify-center gap-3">
            <span className="text-xs font-semibold uppercase tracking-widest text-slate-500">Certified</span>
            {SITE.certifications.map((c) => (
              <Image key={c.name} src={c.img} alt={c.name} width={80} height={44} className="h-12 w-auto rounded-lg border border-slate-200 bg-white object-contain p-1 shadow-sm" />
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-widest text-slate-500">Co-manufacturing partner to</span>
            {partnerNames.map((b) => (
              <span key={b} className="rounded-full border border-gold/50 bg-gold/5 px-3 py-1 text-sm font-semibold text-slate-700">{b}</span>
            ))}
          </div>
        </div>
        )}
      </section>

      {/* Top categories */}
      {stocked.length > 0 && (
        <section className="mx-auto max-w-7xl px-4 pt-14">
          <div className="flex items-end justify-between">
            <div>
              <p className="eyebrow">Top categories</p>
              <h2 className="title-accent mt-2 text-3xl font-bold">Shop by category</h2>
            </div>
            <Link href="/products" className="hidden text-sm font-semibold text-gold-dark hover:underline sm:block">All products →</Link>
          </div>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {stocked.map((c) => (
              <Reveal key={c.slug} stagger repeat from={revealFrom} className="flex">
                <Link href={`/categories/${c.slug}`} className="card card-lift group w-full overflow-hidden p-3">
                  {withImage.some((p) => p.categorySlug === c.slug) ? (
                    <div className="grid grid-cols-2 gap-1.5">
                      {withImage.filter((p) => p.categorySlug === c.slug).slice(0, 4).map((p) => (
                        <Image key={p.slug} src={p.image!} unoptimized={isUploaded(p.image!)} alt="" width={160} height={120} className="aspect-[4/3] w-full rounded-md object-cover ring-1 ring-slate-200 transition-transform duration-500 group-hover:scale-[1.04]" />
                      ))}
                    </div>
                  ) : (
                    // No pictures yet: a calm placeholder instead of an empty box
                    <div className="flex aspect-[2/1] items-center justify-center rounded-md bg-paper text-sm font-semibold text-slate-400">{c.name}</div>
                  )}
                  <div className="flex items-baseline justify-between px-1 pb-1 pt-3">
                    <h3 className={`font-bold ${on ? 'group-hover:text-gold-dark' : 'group-hover:text-forest'}`}>{c.name}</h3>
                    <span className="rounded-full bg-gold/15 px-2 py-0.5 text-xs font-semibold text-gold-dark">{c.product_count} product{c.product_count === 1 ? '' : 's'}</span>
                  </div>
                </Link>
              </Reveal>
            ))}
          </div>
          {onRequest.length > 0 && (
            <p className="mt-4 text-sm text-slate-600">
              Also made to order:{' '}
              {onRequest.map((c, i) => (
                <span key={c.slug}>
                  <Link href={`/categories/${c.slug}`} data-say="made_to_order" className="font-semibold text-slate-800 hover:text-gold-dark">{c.name}</Link>
                  {i < onRequest.length - 1 ? ', ' : '.'}
                </span>
              ))}
            </p>
          )}
        </section>
      )}

      {/* Best sellers: the products ticked in Admin > Products; hidden until any are ticked */}
      {bestSellerCards.length > 0 && (
        // A white band, so the page alternates instead of every section looking the same
        <section className="mt-14 border-y border-slate-200 bg-white py-14" aria-labelledby="best-sellers-title">
          <div className="mx-auto max-w-7xl px-4">
          <p className="eyebrow">From our range</p>
          <h2 id="best-sellers-title" className="title-accent mt-2 text-3xl font-bold">Best sellers</h2>
          <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4 md:gap-4">
            {bestSellerCards.map((p) => (
              <Reveal key={p.slug} stagger repeat from={revealFrom} className="flex">
                <div data-say="product" className="flex w-full"><HomeProductCard p={p} /></div>
              </Reveal>
            ))}
          </div>
          </div>
        </section>
      )}

      {/* Recommended: personal picks from this browser's history, or a mix for first-time visitors */}
      <RecommendedProducts exclude={bestSellerCards.map((p) => p.slug)} revealFrom={revealFrom} />

      {/* Product range */}
      <section id="range" className="mx-auto max-w-7xl scroll-mt-20 px-4 py-14">
        <div className="mb-6">
          <p className="eyebrow">Our product range</p>
          <h2 className="title-accent mt-2 text-3xl font-bold">Made and packed in our factory</h2>
          <p className="mt-2 text-slate-600">
            Open any product for its items, weights and pack sizes. Add products to your enquiry list and ask for one quote.
          </p>
        </div>
        {products.length > 0 ? (
          <ProductExplorer categories={cats} revealFrom={revealFrom} />
        ) : (
          <div className="card flex flex-col items-start gap-3 p-6">
            <p className="font-semibold">Our detailed product list is being published.</p>
            <p className="text-sm text-slate-600">Tell us what you need and we will send the catalogue and price sheet.</p>
            <EnquiryButton label="Request catalogue" source="price_sheet" title="Request our catalogue" />
          </div>
        )}
      </section>

      {/* How ordering works */}
      {/* Dark band with gold, the logo's colours */}
      <section className="bg-ink py-16 text-white">
        <div className="mx-auto max-w-7xl px-4">
          <p className="eyebrow !text-gold">How it works</p>
          <h2 className="title-accent mt-2 text-3xl font-bold">From enquiry to dispatch in four steps</h2>
          {/* Steps light up 1 → 4 (site_ui.ini steps_light_up), or the cards as before */}
          {on && ui.steps_light_up ? (
            <StepsLightUp steps={STEPS} gapMs={ui.steps_gap_ms} />
          ) : (
          <ol className="mt-8 grid gap-4 md:grid-cols-4">
            {STEPS.map((s, i) => (
              <Reveal as="li" key={s.title} delay={i * 120} className="card-lift relative rounded-xl border border-white/10 border-t-4 border-t-gold bg-ink-soft p-5">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-gold text-sm font-extrabold text-ink ring-4 ring-gold/25">{i + 1}</span>
                <h3 className="mt-3 font-semibold">{s.title}</h3>
                <p className="mt-1 text-sm text-slate-300">{s.text}</p>
              </Reveal>
            ))}
          </ol>
          )}
        </div>
      </section>

      <Reveal as="section" className="mx-auto max-w-7xl px-4 pb-20 pt-14">
        <div className="relative flex flex-col items-start justify-between gap-6 overflow-hidden rounded-2xl bg-gradient-to-r from-gold-light via-gold to-gold-dark p-8 text-ink shadow-lg md:flex-row md:items-center">
          {/* Gold box in the logo's colours (it sits under the dark "How it works" band). Soft circles: decoration */}
          <span aria-hidden="true" className="pointer-events-none absolute -right-16 -top-16 h-48 w-48 rounded-full border-[18px] border-white/20" />
          <span aria-hidden="true" className="pointer-events-none absolute -bottom-20 left-1/3 h-40 w-40 rounded-full bg-white/15" />
          <div className="relative">
            <h2 className="text-2xl font-bold">Launching a product or scaling a SKU?</h2>
            <p className="mt-1 text-ink/80">Tell us the format and volume. Our team replies within one working day.</p>
          </div>
          <div className="relative flex gap-3">
            <EnquiryButton label="Send enquiry" title="Send us your enquiry" className="btn-dark" />
            <a href={SITE.whatsapp} target="_blank" rel="noopener" className="btn border border-ink/40 text-ink hover:bg-ink/10">
              WhatsApp
            </a>
          </div>
        </div>
      </Reveal>
    </CatalogueProvider>
  );
}
