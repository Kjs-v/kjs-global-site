// Partners: the brand partner logos in the home page strip (Admin > Website > Partner logos).

import { serverGet } from '@/shared/lib/api';

export type BrandPartner = { name: string; logo: string | null };
export type AdminBrandPartner = BrandPartner & { id: number; logo_file_id: number | null; is_active: boolean; sort_order: number };

/** The partners in the home page strip. Empty (or API down): the built-in names (shared/lib/site.ts). */
export async function brandPartners(): Promise<BrandPartner[]> {
  return (await serverGet<BrandPartner[]>('/public/brand-partners').catch(() => null)) ?? [];
}
