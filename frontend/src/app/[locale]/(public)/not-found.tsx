// Our 404 page, inside the header and footer (CR4). Shown when a public page calls notFound() (e.g. a product
// that doesn't exist), and for any unknown URL through [...rest]/page.tsx.
import type { Metadata } from 'next';
import Container from '@/shared/ui/site/Container';
import { buttonClass } from '@/shared/ui/site/Button';
import HelpLine from '@/shared/ui/HelpLine';

export const metadata: Metadata = { title: 'Page not found' };

export default function NotFound() {
  return (
    <Container className="py-16 text-center">
      <h1 className="text-3xl font-extrabold text-site-navy">We couldn&apos;t find that page</h1>
      <p className="mx-auto mt-3 max-w-xl text-site-ink">The link may be old, or the product may have moved.</p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        {/* Plain links, like ErrorPanel: a full page load is the safest way out of a page that went wrong */}
        {/* eslint-disable @next/next/no-html-link-for-pages -- on purpose, see the line above */}
        <a href="/products" className={buttonClass('accent', 'md')}>Explore Products</a>
        <a href="/" className={buttonClass('ghost', 'md')}>Go to the home page</a>
        {/* eslint-enable @next/next/no-html-link-for-pages */}
      </div>
      <HelpLine className="mt-8 text-sm text-site-muted" linkClass="font-semibold text-site-navy underline" />
    </Container>
  );
}
