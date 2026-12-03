// Website admin: the types of Admin > Website > Hero and Showcase (the numbers, pop-up activity lines).

import type { ActivityLine } from '@/features/website-content';

export type AdminHeroStat = { id: number; number: string; label: string; is_active: boolean; sort_order: number };
export type AdminHero = { stats: AdminHeroStat[]; max_stats: number };
export type AdminActivityLine = ActivityLine & { id: number; is_active: boolean; sort_order: number };
