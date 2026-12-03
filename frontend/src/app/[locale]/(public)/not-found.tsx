// Our 404 page, inside the header and footer (CR4). Shown when a public page calls notFound() (e.g. a product
// that doesn't exist), and for any unknown URL through [...rest]/page.tsx.
import type { Metadata } from 'next';
import ErrorPanel from '@/shared/ui/ErrorPanel';
import { siteUi } from '@/shared/lib/api';
import { SITE } from '@/shared/lib/site';
import Container from '@/shared/ui/site/Container';
import { buttonClass } from '@/shared/ui/site/Button';

export const metadata: Metadata = { title: 'Page not found' };

export default async function NotFound() {
  // siteUi() never throws (API down: the fallback, the old look), so this page can always show
  if ((await siteUi()).new_look) {
    return (
      <Container className="py-16 text-center">
        <h1 className="text-3xl font-extrabold text-site-navy">We couldn&apos;t find that page</h1>
        <p className="mx-auto mt-3 max-w-xl text-site-ink">The link may be old, or the product may have moved.</p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          {/* Plain links, like ErrorPanel: a full page load is the safest way out of a page that went wrong */}
          <a href="/products" className={buttonClass('accent', 'md')}>Explore Products</a>
          <a href="/" className={buttonClass('ghost', 'md')}>Go to the home page</a>
        </div>
        <p className="mt-8 text-sm text-site-muted">
          Need help now? Call <a href={`tel:${SITE.phone.replace(/\s/g, '')}`} className="font-semibold text-site-navy underline">{SITE.phone}</a>
          , <a href={SITE.whatsapp} target="_blank" rel="noopener noreferrer" className="font-semibold text-site-navy underline">WhatsApp us</a>
          {' '}or email <a href={`mailto:${SITE.email}`} className="font-semibold text-site-navy underline">{SITE.email}</a>.
        </p>
      </Container>
    );
  }
  return (
    <ErrorPanel
      title="We couldn't find that page"
      text="The link may be old, or the product may have moved. Try our products page or the home page."
    />
  );
}
