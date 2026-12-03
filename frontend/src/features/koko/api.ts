// Koko: what the website chat sends and gets back.

/** Koko's catalogue card: on the first reply on a product or category page (from the database, not the AI). */
export type KokoCatalogue = {
  category_name: string; category_slug: string;
  products: { name: string; slug: string; image_path: string }[];
};
export type KokoReply = { reply: string; suggest_enquiry: boolean; catalogue?: KokoCatalogue | null };
