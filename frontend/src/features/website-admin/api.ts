// Website admin: the types of Admin > Website > Hero and Showcase (slides, stats, pop-up activity lines).

import type { ActivityLine, HeroTone, PublicHeroSlide } from '@/features/website-content';

export type AdminHeroSlide = PublicHeroSlide & { image_ids: number[]; is_active: boolean; sort_order: number };
export type AdminHeroStat = { id: number; number: string; label: string; is_active: boolean; sort_order: number };
export type AdminHero = { slides: AdminHeroSlide[]; stats: AdminHeroStat[]; tones: HeroTone[]; max_slides: number; max_stats: number; max_images: number };
export type AdminActivityLine = ActivityLine & { id: number; is_active: boolean; sort_order: number };
