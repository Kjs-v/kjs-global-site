// Website content: offers, the home page hero and the pop-up activity lines the API sends.

import { serverGet } from '@/shared/lib/api';

export type Offer = { id: number; text: string; link: string };

// ---------- Home page hero (Admin > Website > Hero) ----------
export type HeroTone = 'gold' | 'rose' | 'cream';
export type PublicHeroSlide = { id: number; eyebrow: string; title: string; text: string; cta_text: string; cta_link: string; tone: HeroTone; images: string[] };
export type PublicHero = { slides: PublicHeroSlide[]; stats: { number: string; label: string }[] };

/** The admin's slides and stats. Empty (or API down): the home page keeps its built-in ones. */
export async function publicHero(): Promise<PublicHero> {
  return (await serverGet<PublicHero>('/public/hero').catch(() => null)) ?? { slides: [], stats: [] };
}

// ---------- Website showcase (Admin > Website > Pop-up activity; partner logos: features/partners) ----------
export type ActivityLine = { text: string; happened_at: string };
