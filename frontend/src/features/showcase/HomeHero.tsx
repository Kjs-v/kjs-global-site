// The new home page's first section (home_hero), as in the catalogue design (7 Dec 2026): a big heading, the client
// logos in two rows (four, then the rest), the line under it, one button, and the turning pack ring on the right.
import type { PublicPack } from '@/features/website-builder';
import Container from '@/shared/ui/site/Container';
import { buttonClass } from '@/shared/ui/site/Button';
import PackCarousel from './PackCarousel';
import type { Logo } from './showcase';

/** main: the page's h1 (the first section); false = an h2 (the page has its h1 above) */
type Props = { title: string; text: string; logos: Logo[]; packs: PublicPack[]; carouselSeconds: number; main?: boolean };

// A white tile per logo (logos are made for white, also in dark mode: bg-[#fff], since the dark theme turns
// .bg-white dark in globals.css)
const TILE = 'grid h-[clamp(64px,5vw,88px)] place-items-center rounded-2xl border border-site-line bg-[#fff] px-4 py-2.5 shadow-site';

export default function HomeHero({ title, text, logos, packs, carouselSeconds, main = true }: Props) {
  const Heading = main ? 'h1' : 'h2';
  return (
    <section className="relative overflow-hidden" aria-labelledby="home-title">
      {/* the soft gold glow behind the packs */}
      <div className="pointer-events-none absolute -right-[12vw] top-1/2 aspect-square w-[min(70vw,900px)] -translate-y-1/2 rounded-full bg-[radial-gradient(circle,rgb(var(--site-accent)/0.35),transparent_65%)] opacity-60" aria-hidden="true" />
      {/* On a wide screen the words on the left and the packs beside them; without packs the words keep the whole
          width. On a phone the packs come below. */}
      <Container className={`relative py-8 md:py-10 ${packs.length > 0 ? 'lg:grid lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1.3fr)] lg:items-center lg:gap-8' : ''}`}>
        <div className="flex min-w-0 flex-col gap-6">
          <Heading id="home-title" className="text-[clamp(38px,5vw,84px)] font-black leading-[0.98] tracking-[-0.03em] text-site-navy [text-wrap:balance]">{title}</Heading>
          {logos.length > 0 && (
            // four to a row from tablet width, so seven logos sit as 4 + 3
            <ul className="grid max-w-[660px] grid-cols-2 gap-2.5 sm:grid-cols-4" aria-label="Clients we make for">
              {logos.map((l) => (
                <li key={l.name} className={TILE}>
                  {l.logo
                    // eslint-disable-next-line @next/next/no-img-element -- an uploaded logo (Admin > Website > Partner logos)
                    ? <img src={l.logo} alt={l.name} className="max-h-[clamp(40px,3.6vw,60px)] w-auto max-w-full object-contain" />
                    // no picture: the name in the same white tile, so a mixed row lines up
                    : <span className="text-center text-sm font-semibold text-[#0f172a]">{l.name}</span>}
                </li>
              ))}
            </ul>
          )}
          {text && <p className="max-w-[34ch] text-[clamp(18px,1.6vw,26px)] leading-snug text-site-muted">{text}</p>}
          <div>
            {/* KJS India's main website (Vineet, 7 Dec 2026), in a new tab so this site stays open */}
            <a href="https://kjsindia.com/" target="_blank" rel="noopener noreferrer" className={buttonClass('accent', 'lg', 'rounded-lg text-[1.08rem] hover:-translate-y-0.5')}>
              Explore Our Capabilities <span aria-hidden="true">↗</span>
            </a>
          </div>
        </div>
        {packs.length > 0 && <div className="mt-8 min-w-0 lg:mt-0"><PackCarousel packs={packs} seconds={carouselSeconds} /></div>}
      </Container>
    </section>
  );
}
