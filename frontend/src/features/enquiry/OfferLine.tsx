// The new home page's offer line (offer_line): "Planning a bulk order?" with the quote button.
import Container from '@/shared/ui/site/Container';
import { buttonClass } from '@/shared/ui/site/Button';
import EnquiryButton from './EnquiryButton';

export default function OfferLine() {
  return (
    <section className="py-12" aria-labelledby="offer-line">
      <Container>
        {/* Its own fixed colours: the theme's "navy" turns near-white in dark mode, which made this box white there */}
        <div className="flex flex-col items-start justify-between gap-4 rounded-site bg-[#0f172a] p-6 text-white shadow-site dark:border dark:border-site-line dark:bg-site-card md:flex-row md:items-center md:p-8">
          <div>
            <h2 id="offer-line" className="text-2xl font-bold">Planning a bulk order?</h2>
            <p className="mt-1 opacity-80">Tell us the product, pack and volume. Our sales team replies within one working day.</p>
          </div>
          <EnquiryButton label="Get a quote" source="quote" title="Get a quote" className={buttonClass('accent', 'lg')} />
        </div>
      </Container>
    </section>
  );
}
