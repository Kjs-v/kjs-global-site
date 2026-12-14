// Website builder: the page editor's rules (pure, so tests/site-pages.test.mjs checks them). The server checks the same
// rules again (backend site_builder_service.save_page): these only keep the screen honest before saving.

export type SectionRow = { section: string; is_active: boolean };

/** The names people see. A section the code adds later shows its code name until it gets a label here. */
export const SECTION_LABELS: Record<string, string> = {
  home_hero: 'Hero: title, client logos, pack carousel',
  stats: 'Numbers (tons per day, packaging stations, year)',
  offer_line: '"Planning a bulk order?" line',
  product_tabs: 'Product tabs (All products, Private label)',
  featured_ring: 'Featured products ring',
  category_tiles: 'Category tiles',
  product_lists: 'Product lists by category',
  product_list: 'Product list',
  client_packs: 'Packs we make (client packs)',
  product_intro: 'Product intro',
  type_nav: 'Types of this product',
  pack_picker: 'Pack picker',
  moq_flow: 'Minimum order steps',
  enquiry: 'Enquiry',
  label_demo: '3D label demo',
  label_route: 'From enquiry to dispatch (4 steps)',
};

export const PAGE_LABELS: Record<string, string> = {
  home: 'Home',
  products: 'Products',
  category: 'A category page',
  product: 'A product page',
  private_label: 'Private label',
};

export const sectionLabel = (name: string) => SECTION_LABELS[name] ?? name;
export const pageLabel = (name: string) => PAGE_LABELS[name] ?? name;

/** The list with the section at `index` moved by `delta` places (-1 = up, 1 = down). Out of range: unchanged. */
export function moveSection(rows: SectionRow[], index: number, delta: number): SectionRow[] {
  const to = index + delta;
  if (index < 0 || index >= rows.length || to < 0 || to >= rows.length || delta === 0) return rows;
  const next = rows.slice();
  const [row] = next.splice(index, 1);
  next.splice(to, 0, row);
  return next;
}

/** The list with the section at `index` switched on or off. Out of range: unchanged. */
export function toggleSection(rows: SectionRow[], index: number): SectionRow[] {
  if (index < 0 || index >= rows.length) return rows;
  return rows.map((r, i) => (i === index ? { ...r, is_active: !r.is_active } : r));
}

/** Why the page can't be saved as it is, or null: at least one section on (a page can't be empty). */
export function saveProblem(rows: SectionRow[]): string | null {
  if (rows.length === 0) return 'This page has no sections.';
  if (!rows.some((r) => r.is_active)) return 'Keep at least one section on: a page can\'t be empty.';
  const names = rows.map((r) => r.section);
  const twice = names.find((n, i) => names.indexOf(n) !== i);
  if (twice) return `${sectionLabel(twice)} is listed twice.`;
  return null;
}

/** Same order and switches? (to show "unsaved changes") */
export const sameRows = (a: SectionRow[], b: SectionRow[]) =>
  a.length === b.length && a.every((r, i) => r.section === b[i].section && r.is_active === b[i].is_active);
