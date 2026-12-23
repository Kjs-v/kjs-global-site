// The new / change search task form's answers (Tasks.tsx): the choices it offers, and how they become the lead
// platform's task and back.
import { countryByCode } from "@/shared/lib/countries";
import type { Task } from "./types";

/** What KJS sells, by factory unit: picking a product picks its unit. Stored lower case, as the agent matches it. */
export const GROUPS = [
  { unit: "unit2" as const, label: "Biscuits and sweets · Unit 2", items: ["Wafers", "Biscuits", "Chocolate", "Cakes", "Marshmallow", "Confectionery", "Snacks"] },
  { unit: "unit1" as const, label: "Coffee and drinks · Unit 1", items: ["Coffee", "Instant coffee", "Coffee premix", "Stick packs"] },
];
/** Short names we use; every other country has its full name from the shared list. */
const SHORT: Record<string, string> = { AE: "UAE", GB: "UK", US: "USA", CI: "Ivory Coast" };
export const REGIONS = [
  { label: "Gulf (6)", cs: ["AE", "SA", "OM", "QA", "KW", "BH"] },
  { label: "West Africa", cs: ["NG", "GH", "CI"] },
  { label: "East Africa", cs: ["KE", "TZ", "UG"] },
  { label: "Europe", cs: ["DE", "GB", "NL", "FR"] },
];
export const WHO = {
  bulk: { label: "Importers and distributors", hint: "Companies that buy in bulk and sell on.", tag: "Recommended", buyers: ["importer", "distributor", "wholesaler"] },
  shops: { label: "Shops and supermarkets", hint: "Retail chains and stores that may want private label.", tag: "", buyers: ["retail_chain", "retailer"] },
  now: { label: "Buyers asking right now", hint: "Buy requests and tenders posted online.", tag: "Fewer, but hot", buyers: ["importer", "distributor", "wholesaler", "retail_chain"] },
};
export type Who = keyof typeof WHO;
export const OFTEN = [{ m: 1440, label: "Every day" }, { m: 4320, label: "Every 3 days" }, { m: 10080, label: "Every week" }];
export const SIZES = [{ n: 10, label: "A few (10)" }, { n: 30, label: "Normal (30)" }, { n: 60, label: "Many (60)" }];
export const ALL_FAIRS = ["anuga", "ism", "sial"];

export const lower = (xs: string[]) => xs.map((x) => x.toLowerCase());
export const ALL_PRODUCTS = GROUPS.flatMap((g) => lower(g.items));
export const countryName = (c: string) => SHORT[c] ?? countryByCode(c)?.name ?? c;
export const nice = (p: string) => GROUPS.flatMap((g) => g.items).find((x) => x.toLowerCase() === p) ?? p;
export const list = (xs: string[]) => (xs.length < 2 ? xs[0] || "" : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
export const short = (xs: string[]) => (xs.length > 4 ? `${xs.slice(0, 3).join(", ")} and ${xs.length - 3} more` : list(xs));

/** The answers, and the rest of the task kept as it was (so editing a task changes only what the form shows).
 * was: the "who" the task was opened with. own: the product words typed in "Your own product words". */
export type Form = { task: Task; who: Who; was: Who; own: string[]; fairs: boolean; name: string | null };

export const EMPTY: Task = {
  name: "", products: ["wafers", "biscuits"], units: ["unit2"], locations: [], countries: ["AE", "SA"], buyer_types: WHO.bulk.buyers,
  languages: ["en"], keywords: [], exclude_keywords: ["job", "vacancy", "recipe"], sources: [], directory_urls: [], feed_urls: [], fairs: [],
  schedule_minutes: 1440, keep_rule: "all", keep_min_score: 70, min_score: 40, max_companies_per_run: 30, enabled: true,
};

export const TEMPLATES: { label: string; hint: string; set: Partial<Task>; who: Who; fairs: boolean }[] = [
  { label: "Gulf wafer importers", hint: "Wafers, biscuits · 6 Gulf countries · daily", who: "bulk", fairs: true,
    set: { products: ["wafers", "biscuits"], countries: REGIONS[0].cs, schedule_minutes: 1440, languages: ["en", "ar"] } },
  { label: "Coffee distributors, Africa", hint: "Instant coffee, premix · West + East Africa · every 3 days", who: "bulk", fairs: false,
    set: { products: ["instant coffee", "coffee premix"], countries: [...REGIONS[1].cs, ...REGIONS[2].cs], schedule_minutes: 4320, languages: ["en", "fr"] } },
  { label: "Private label, Europe", hint: "Biscuits, chocolate · supermarkets · weekly", who: "shops", fairs: true,
    set: { products: ["biscuits", "chocolate"], countries: REGIONS[3].cs, schedule_minutes: 10080, languages: ["en", "de", "fr"] } },
  { label: "Tenders and buy requests", hint: "All products · Gulf + Africa · daily", who: "now", fairs: false,
    set: { products: ["wafers", "biscuits", "instant coffee"], countries: [...REGIONS[0].cs, ...REGIONS[1].cs], schedule_minutes: 1440 } },
];

/** An existing task read back into the answers. "Buyers asking right now" = feeds without maps, or (saved with no feed)
 * web search alone for both importers and shops. */
export function toForm(t: Task): Form {
  const has = (s: string) => t.sources.includes(s), buys = (b: string) => t.buyer_types.includes(b);
  const shops = buys("retail_chain") && !buys("importer");
  const now = (has("news_feeds") && !has("osm")) || (has("web_search") && !has("osm") && !has("wikidata") && buys("importer") && buys("retail_chain"));
  const who: Who = now ? "now" : shops ? "shops" : "bulk";
  return { task: { ...t, fairs: t.fairs || [] }, who, was: who, own: ownWords(t.products), fairs: has("trade_fairs"), name: t.id ? t.name : null };
}

/** A saved task whose "who" was not changed keeps its own sources and buyer types, also ones this form can't show. */
const asSaved = (f: Form) => !!f.task.id && f.who === f.was;

/** Where the agent looks, from the answers. Maps and company lists for importers and shops; web search always; the
 * buy-request feeds, list pages and trade fairs when the task has them. */
export function sourcesOf(f: Form): string[] {
  const usual = f.who === "now" ? ["web_search"] : ["osm", "wikidata", "web_search"];
  const s = asSaved(f) ? f.task.sources.filter((x) => ["osm", "wikidata", "web_search"].includes(x)) : [...usual];
  if (f.task.feed_urls.length) s.push("news_feeds");
  if (f.task.directory_urls.length) s.push("directory_pages");
  if (f.fairs) s.push("trade_fairs");
  return s.length ? s : usual;
}
export const buyersOf = (f: Form) => (asSaved(f) && f.task.buyer_types.length ? f.task.buyer_types : WHO[f.who].buyers);

export const ownWords = (products: string[]) => products.filter((p) => !ALL_PRODUCTS.includes(p));

/** The own-words box changed: its words replace only the ones typed there before, never a product picked with a
 * button (also not while "coffee jelly" is being typed and reads "coffee" for a moment). */
export function typeOwn(f: Form, words: string[]): Form {
  const picked = f.task.products.filter((p) => !f.own.includes(p));
  const own = [...new Set(lower(words))].filter((w) => !picked.includes(w));
  return { ...f, own, task: { ...f.task, products: [...picked, ...own] } };
}

/** A product button changed the list: a typed word that was switched off leaves the box too. */
export const pickProducts = (f: Form, products: string[]): Form =>
  ({ ...f, own: f.own.filter((w) => products.includes(w)), task: { ...f.task, products } });
