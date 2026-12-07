// The new website look: the two tabs above the product pages (product_tabs): All products · Private label. As in the
// catalogue design (7 Dec 2026): big pills, the current one gold.
import Link from 'next/link';

const TABS = [
  { key: 'all', href: '/products', label: 'All products' },
  { key: 'private', href: '/private-label', label: 'Private label' },
] as const;

export default function ProductTabs({ active }: { active: 'all' | 'private' | null }) {
  return (
    <nav aria-label="Product pages" className="flex flex-wrap gap-2">
      {TABS.map((t) => (
        <Link
          key={t.key}
          href={t.href}
          aria-current={active === t.key ? 'page' : undefined}
          className={`inline-flex min-h-12 items-center rounded-full border px-6 font-bold no-underline ${active === t.key ? 'border-site-accent bg-site-accent text-site-on-accent' : 'border-site-line bg-site-card text-site-navy hover:border-site-gold'}`}
        >
          {t.label}
        </Link>
      ))}
    </nav>
  );
}
