// Catalogue: the types of categories and products the API sends (/public/categories, /public/products, Admin > Products).

export type Category = {
  id: number; slug: string; name: string; description: string; product_count: number;
  parent?: string | null; // the category it sits inside (config/catalogue.ini [catalogue.groups]); none = top level
};

/** One catalogue item of a product (R19): item number, optional variant, pack weight, pieces per box, boxes per case. */
export type ProductItem = { no: string; variant: string; weight: string; pieces: number; per_case: number };

export type Product = {
  id: number; slug: string; name: string; description: string; pack_formats: string; moq: string;
  items?: ProductItem[]; // its own field since R19 (was "• Item" lines in the description)
  image_path: string; private_label: boolean; is_best_seller: boolean; category_slug: string; category_name: string;
  offer_percent: number | null; // "Up to X% OFF" badge; null = no offer
  photo_url?: string | null; // first photo uploaded with "Show on website" (Admin > Products > Photos & files)
  // The new website's product page (D3), e.g. ["Classic", "Strong"]; optional: an older API doesn't send them
  blends?: string[]; bulk_sizes?: string[]; pack_kinds?: string[];
};

/** Admin > Products > Categories: every category with its Show/Hide switch. */
export type AdminCategory = {
  id: number; slug: string; name: string; product_count: number;
  is_active: boolean; // its own switch
  visible: boolean; // on the public site (its switch and its parent's are on)
  parent: string | null; // slug of the category it sits inside
};
export type PublicFile = { id: number; name: string; content_type: string; url: string };
