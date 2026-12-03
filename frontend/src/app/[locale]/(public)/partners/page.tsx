// P6: Partner programme. Sales agents, referral partners, forwarders and distributors apply to refer buyers.
// The partner dashboard and commissions come in Stage 2. Real content only: no commission numbers or
// testimonials until KJS gives real ones (backlog A47).
import type { Metadata } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';
import { PartnerForm, partnerLabel, type PartnerType } from '@/features/partners';
import { features, serverGet, texts } from '@/shared/lib/api';
import Container from '@/shared/ui/site/Container';
import Eyebrow from '@/shared/ui/site/Eyebrow';
import { type Category } from '@/features/catalogue';

export const metadata: Metadata = {
  title: 'Partner programme',
  description: 'Sales agents, referral partners, freight forwarders and distributors: refer buyers to KJS India.',
};

const BENEFITS = [
  { t: 'Commission on orders', d: 'Earn on confirmed orders from buyers you refer (terms agreed with our team).' },
  { t: 'A real factory behind you', d: 'Stick packs, blending, packaging and warehousing in Hyderabad, FSSC 22000 certified.' },
];

// Who can apply: the partner types in the form, with what each one does
const WHO: { type: PartnerType; d: string }[] = [
  { type: 'agent', d: 'You sell to retailers, distributors or brands in your market.' },
  { type: 'broker', d: 'You know buyers who need a manufacturer and introduce them to us.' },
  { type: 'forwarder', d: 'You ship for importers and can point them to a supplier.' },
  { type: 'distributor', d: 'You buy and resell food and drink products in your region.' },
];

// The steps people really go through today (the form, then our partnerships team)
const STEPS = [
  { t: 'Apply', d: 'Fill in the form on this page.' },
  { t: 'We contact you', d: 'Our partnerships team gets in touch to understand your markets and buyers.' },
  { t: 'Agree the terms', d: 'Commission and how referrals work are agreed with our team, then you start referring buyers.' },
];

/** The page (the new look, D9): the same content and form, in the new style. */
function NewPartners({ intro, stocked }: { intro: string; stocked: Category[] }) {
  const card = 'rounded-site border border-site-line bg-site-card p-4';
  return (
    <Container className="space-y-14 py-12">
      <div className="grid gap-10 md:grid-cols-5">
        <div className="space-y-5 md:col-span-2">
          <Eyebrow>Partner programme</Eyebrow>
          <h1 className="text-3xl font-extrabold text-site-navy md:text-4xl">Grow with KJS India</h1>
          <p className="text-site-ink">{intro}</p>
          <ul className="list-none space-y-3 p-0">
            {BENEFITS.map((b) => (
              <li key={b.t} className={card}>
                <p className="font-semibold text-site-navy">{b.t}</p>
                <p className="text-sm text-site-ink">{b.d}</p>
              </li>
            ))}
          </ul>
        </div>
        <div className="rounded-site border border-site-line bg-site-card p-6 shadow-site md:col-span-3">
          <PartnerForm />
        </div>
      </div>
      <section aria-labelledby="who-title">
        <h2 id="who-title" className="text-2xl font-bold text-site-navy">Who can apply</h2>
        <ul className="mt-5 grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-4">
          {WHO.map((w) => (
            <li key={w.type} className={card}>
              <p className="font-semibold text-site-navy">{partnerLabel(w.type)}</p>
              <p className="mt-1 text-sm text-site-ink">{w.d}</p>
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="how-title" className="rounded-site bg-site-navy p-5 text-site-bg md:p-8">
        <h2 id="how-title" className="text-2xl font-bold">How it works</h2>
        <ol className="mt-5 grid list-none gap-4 p-0 md:grid-cols-3">
          {STEPS.map((s, i) => (
            <li key={s.t} className="rounded-site border border-site-bg/20 p-4">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-site-accent text-sm font-extrabold text-site-on-accent">{i + 1}</span>
              <h3 className="mt-3 font-semibold">{s.t}</h3>
              <p className="mt-1 text-sm opacity-80">{s.d}</p>
            </li>
          ))}
        </ol>
      </section>
      {stocked.length > 0 && (
        <section aria-labelledby="buy-title">
          <h2 id="buy-title" className="text-2xl font-bold text-site-navy">What your buyers can order</h2>
          <p className="mt-1 text-site-ink">Our current catalogue, for private label and export.</p>
          <ul className="mt-5 flex list-none flex-wrap gap-2 p-0">
            {stocked.map((c) => (
              <li key={c.slug}>
                <Link href={`/categories/${c.slug}`} className="inline-flex min-h-11 items-center rounded-full border border-site-line bg-site-card px-4 text-sm font-semibold text-site-navy no-underline hover:border-site-gold">
                  {c.name} <span className="ml-1 font-normal text-site-muted">({c.product_count})</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Container>
  );
}

export default async function PartnersPage() {
  // A failed categories list only hides that section: the form must always show
  const [f, t, categories] = await Promise.all([features(), texts(), serverGet<Category[]>('/public/categories').catch(() => null)]);
  if (!f.partners) notFound();
  // Only categories with products in the catalogue (none shown if the list didn't load)
  const stocked = (categories ?? []).filter((c) => c.product_count > 0);
  return <NewPartners intro={t['partners.intro'] ?? 'Refer buyers to KJS India and grow with us.'} stocked={stocked} />;
}
