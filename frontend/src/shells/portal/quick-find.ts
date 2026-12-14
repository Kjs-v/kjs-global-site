// Ctrl K quick find (QuickFind.tsx): every page this person may open, from the menu rules (navFor), and the
// search over them. Plain functions (no React), unit-tested (tests/admin.test.mjs).
import type { NavGroup } from './nav';

export type Place = { href: string; label: string; group: string };

/** One entry per page: each link, and each of its tabs when it has more than one ("Employees: Team"). */
export function placesOf(nav: NavGroup[]): Place[] {
  const out: Place[] = [];
  const seen = new Set<string>();
  const add = (p: Place) => { if (!seen.has(p.href)) { seen.add(p.href); out.push(p); } };
  for (const g of nav) for (const n of g.items) {
    if (n.tabs && n.tabs.length > 1) for (const t of n.tabs) add({ href: t.href, label: t.label === n.label ? t.label : `${n.label}: ${t.label}`, group: g.group });
    else add({ href: n.href, label: n.label, group: g.group });
  }
  return out;
}

/** The places that match every word typed (in the name or its group), best first: a name that starts with the
 * text, then a word in the name that does, then the rest; menu order inside each. Empty text: everything. */
export function findPlaces(places: readonly Place[], text: string, max = 8): Place[] {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return places.slice(0, max);
  const q = words.join(' ');
  const scored = places.flatMap((p, i) => {
    const name = p.label.toLowerCase(), all = `${name} ${p.group.toLowerCase()}`;
    if (!words.every((w) => all.includes(w))) return [];
    const rank = name.startsWith(q) ? 0 : name.split(/[\s:&]+/).some((w) => w.startsWith(words[0])) ? 1 : 2;
    return [{ p, rank, i }];
  });
  return scored.sort((a, b) => a.rank - b.rank || a.i - b.i).slice(0, max).map((s) => s.p);
}
