// Website content: the home page's numbers and the pop-up activity lines the API sends.

import { serverGet } from '@/shared/lib/api';

// ---------- The home page's numbers (Admin > Website > Hero) ----------
export type PublicHero = { stats: { number: string; label: string }[] };

/** The admin's numbers. None (or API down): the home page leaves its numbers section out. */
export async function publicHero(): Promise<PublicHero> {
  const got = await serverGet<PublicHero>('/public/hero').catch(() => null);
  return { stats: Array.isArray(got?.stats) ? got.stats : [] };
}

// ---------- Website showcase (Admin > Website > Pop-up activity; partner logos: features/partners) ----------
export type ActivityLine = { text: string; happened_at: string };
