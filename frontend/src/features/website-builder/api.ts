// Website builder: what the API sends (backend site_builder_service), and the website's own reads.
import { serverGet } from '@/shared/lib/api';
import type { SectionRow } from './sections';

export type AdminPages = { pages: Record<string, SectionRow[]> };
export type AdminPack = {
  id: number; name: string; client: string; photo_file_id: number | null; photo: string | null;
  category_id: number | null; is_active: boolean; sort_order: number;
};
export type AdminPacks = {
  packs: AdminPack[]; max_packs: number; name_max: number; client_max: number;
  categories: { id: number; name: string; is_active: boolean }[]; // for the pack's category dropdown
};
/** category: its category's slug; null = general (home ring only). Packs of a category switched off never come. */
export type PublicPack = { name: string; client: string; photo: string; category: string | null };
export type SiteLayout = Record<string, string[]>;

/** Fallback only (the API down or older): every section of each page, in the default order. The real list is
 *  backend site_builder_service.PAGES, sent by /public/site-layout. */
export const DEFAULT_LAYOUT: SiteLayout = {
  home: ['home_hero', 'stats', 'offer_line'],
  products: ['product_tabs', 'featured_ring', 'category_tiles', 'product_lists', 'client_packs'],
  category: ['product_tabs', 'product_list', 'client_packs'],
  product: ['product_intro', 'type_nav', 'pack_picker', 'moq_flow', 'enquiry'],
  private_label: ['product_tabs', 'label_demo', 'label_route', 'enquiry'],
};

/** The sections each website page shows, in order. API down: the default order (a page is never blank). */
export async function siteLayout(): Promise<SiteLayout> {
  const got = await serverGet<SiteLayout>('/public/site-layout').catch(() => null);
  return got && typeof got === 'object' ? { ...DEFAULT_LAYOUT, ...got } : DEFAULT_LAYOUT;
}

/** The client packs the website shows (on, with a photo). API down: none. */
export async function clientPacks(): Promise<PublicPack[]> {
  const got = await serverGet<PublicPack[]>('/public/client-packs').catch(() => null);
  return Array.isArray(got) ? got : [];
}
