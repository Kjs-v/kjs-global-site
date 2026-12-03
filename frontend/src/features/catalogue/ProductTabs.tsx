// The new website look: the two tabs above the product pages (product_tabs): All products · Private label.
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
          className={`min-h-11 rounded-full px-5 py-2.5 text-sm font-bold no-underline ${active === t.key ? 'bg-site-navy text-site-bg' : 'border border-site-line bg-site-card text-site-navy hover:border-site-gold'}`}
        >
          {t.label}
        </Link>
      ))}
    </nav>
  );
}
